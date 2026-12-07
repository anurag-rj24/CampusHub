from flask import render_template, request, redirect, url_for, session, flash
from configs.database import get_db
from middlewares.auth_middleware import login_required, log_audit


def register_campus_routes(app):
    @app.route('/lost-found', methods=['GET', 'POST'])
    @login_required()
    def lost_found_hub():
        user = session['user']
        user_id = user['user_id']
        conn = get_db()
        cursor = conn.cursor(dictionary=True)

        if request.method == 'POST':
            item_type = request.form.get('item_type', 'FOUND')
            title = request.form.get('title')
            category = request.form.get('category', 'OTHER')
            description = request.form.get('description')
            location = request.form.get('location')
            current_custody = request.form.get('current_custody')
            contact_info = request.form.get('contact_info', user.get('email', ''))

            if not title or not description or not location or not current_custody:
                flash("Please fill in all mandatory fields to post the item.", "danger")
            else:
                cursor.execute("""
                    INSERT INTO lost_found_item (item_type, title, category, description, location, current_custody, reported_by, contact_info, item_status, reported_date)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'AVAILABLE', CURRENT_DATE)
                """, (item_type, title, category, description, location, current_custody, user_id, contact_info))
                conn.commit()
                log_audit(user_id, 'INSERT', 'lost_found_item', cursor.lastrowid, f"Reported {item_type} item: {title}")
                flash("🎉 Item successfully posted to Campus Lost & Found repository!", "success")
                return redirect(url_for('lost_found_hub'))

        filter_type = request.args.get('type', 'ALL')
        filter_cat = request.args.get('category', 'ALL')
        search_q = request.args.get('q', '').strip()

        query = """
            SELECT lf.*, u.first_name, u.last_name, u.role
            FROM lost_found_item lf
            JOIN users u ON lf.reported_by = u.user_id
            WHERE 1=1
        """
        params = []

        if filter_type in ['FOUND', 'LOST']:
            query += " AND lf.item_type = %s"
            params.append(filter_type)
        if filter_cat != 'ALL':
            query += " AND lf.category = %s"
            params.append(filter_cat)
        if search_q:
            query += " AND (lf.title LIKE %s OR lf.description LIKE %s OR lf.location LIKE %s OR lf.current_custody LIKE %s)"
            like_term = f"%{search_q}%"
            params.extend([like_term, like_term, like_term, like_term])

        query += " ORDER BY lf.created_at DESC"
        cursor.execute(query, tuple(params))
        items = cursor.fetchall()

        cursor.close()
        conn.close()

        return render_template('lost_found.html', items=items, filter_type=filter_type, filter_cat=filter_cat, search_q=search_q)


    @app.route('/lost-found/update-status/<int:item_id>', methods=['POST'])
    @login_required()
    def lost_found_update_status(item_id):
        user_id = session['user']['user_id']
        new_status = request.form.get('item_status')
        new_custody = request.form.get('current_custody')

        conn = get_db()
        cursor = conn.cursor(dictionary=True)

        if new_status:
            if new_custody:
                cursor.execute("""
                    UPDATE lost_found_item
                    SET item_status = %s, current_custody = %s
                    WHERE item_id = %s
                """, (new_status, new_custody, item_id))
            else:
                cursor.execute("""
                    UPDATE lost_found_item
                    SET item_status = %s
                    WHERE item_id = %s
                """, (new_status, item_id))
            conn.commit()
            log_audit(user_id, 'UPDATE', 'lost_found_item', item_id, f"Updated status of item {item_id} to {new_status}")
            flash(f"Item status successfully updated to {new_status.replace('_', ' ')}!", "success")

        cursor.close()
        conn.close()
        return redirect(url_for('lost_found_hub'))
