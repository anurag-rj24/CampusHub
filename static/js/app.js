document.addEventListener('DOMContentLoaded', () => {
    initTheme();
    initSidebar();
    initSidebarScroll();
    initSearchFilters();
});

function initTheme() {
    const savedTheme = localStorage.getItem('campushub_theme') || 'dark';
    document.documentElement.setAttribute('data-theme', savedTheme);
    updateThemeIcon(savedTheme);
}

function toggleTheme() {
    const current = document.documentElement.getAttribute('data-theme') || 'dark';
    const next = current === 'dark' ? 'light' : 'dark';
    document.documentElement.setAttribute('data-theme', next);
    localStorage.setItem('campushub_theme', next);
    updateThemeIcon(next);
}

function updateThemeIcon(theme) {
    const icon = document.getElementById('theme-icon');
    if (icon) {
        icon.textContent = theme === 'dark' ? '☀️' : '🌙';
    }
}

function initSearchFilters() {
    document.querySelectorAll('[data-table-search]').forEach(input => {
        const targetId = input.getAttribute('data-table-search');
        const table = document.getElementById(targetId);
        if (!table) return;

        input.addEventListener('input', (e) => {
            const query = e.target.value.toLowerCase().trim();
            const rows = table.querySelectorAll('tbody tr');

            rows.forEach(row => {
                const text = row.textContent.toLowerCase();
                row.style.display = text.includes(query) ? '' : 'none';
            });
        });
    });
}

function openModal(id) {
    const modal = document.getElementById(id);
    if (modal) {
        modal.classList.add('active');
        document.body.style.overflow = 'hidden';
    }
}

function closeModal(id) {
    const modal = document.getElementById(id);
    if (modal) {
        modal.classList.remove('active');
        document.body.style.overflow = '';
    }
}

document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
        document.querySelectorAll('.modal-overlay.active').forEach(m => m.classList.remove('active'));
        document.body.style.overflow = '';
    }
});

document.addEventListener('click', (e) => {
    if (e.target.classList.contains('modal-overlay')) {
        e.target.classList.remove('active');
        document.body.style.overflow = '';
    }
});

function exportTableToCSV(tableId, filename = 'export.csv') {
    const table = document.getElementById(tableId);
    if (!table) return;

    let csv = [];
    const rows = table.querySelectorAll('tr');

    rows.forEach(row => {
        if (row.style.display === 'none') return;
        let rowData = [];
        const cols = row.querySelectorAll('th, td');
        cols.forEach(col => {
            if (col.classList.contains('no-export')) return;
            let text = col.innerText.replace(/"/g, '""').trim();
            rowData.push('"' + text + '"');
        });
        csv.push(rowData.join(','));
    });

    const csvFile = new Blob([csv.join('\n')], { type: 'text/csv' });
    const downloadLink = document.createElement('a');
    downloadLink.download = filename;
    downloadLink.href = window.URL.createObjectURL(csvFile);
    downloadLink.style.display = 'none';
    document.body.appendChild(downloadLink);
    downloadLink.click();
    document.body.removeChild(downloadLink);
}

function initSidebar() {
    const isCollapsed = localStorage.getItem('campushub_sidebar_collapsed') === 'true';
    const appContainer = document.getElementById('appContainer');
    if (appContainer && isCollapsed && window.innerWidth > 1024) {
        appContainer.classList.add('sidebar-collapsed');
    }
}

function initSidebarScroll() {
    const sidebarNav = document.querySelector('.sidebar-nav') || document.querySelector('.sidebar');
    if (!sidebarNav) return;

    const savedScroll = sessionStorage.getItem('campushub_sidebar_scroll');
    if (savedScroll !== null) {
        sidebarNav.scrollTop = parseInt(savedScroll, 10);
    } else {
        const activeLink = sidebarNav.querySelector('.nav-link.active');
        if (activeLink) {
            const rect = activeLink.getBoundingClientRect();
            const navRect = sidebarNav.getBoundingClientRect();
            if (rect.bottom > navRect.bottom || rect.top < navRect.top) {
                activeLink.scrollIntoView({ block: 'nearest' });
            }
        }
    }

    sidebarNav.addEventListener('scroll', () => {
        sessionStorage.setItem('campushub_sidebar_scroll', sidebarNav.scrollTop);
    }, { passive: true });

    document.querySelectorAll('.sidebar-nav .nav-link').forEach(link => {
        link.addEventListener('click', () => {
            sessionStorage.setItem('campushub_sidebar_scroll', sidebarNav.scrollTop);
        });
    });
}

function toggleSidebar() {
    const appContainer = document.getElementById('appContainer');
    const sidebar = document.getElementById('mainSidebar');
    if (!appContainer) return;

    if (window.innerWidth <= 1024) {
        if (sidebar) {
            sidebar.classList.toggle('mobile-open');
        }
        const backdrop = document.getElementById('sidebarBackdrop');
        if (backdrop) {
            backdrop.classList.toggle('active');
        }
    } else {
        const isCollapsed = appContainer.classList.toggle('sidebar-collapsed');
        localStorage.setItem('campushub_sidebar_collapsed', isCollapsed);
    }

    setTimeout(() => {
        window.dispatchEvent(new Event('resize'));
    }, 350);
}

function switchContentTab(tabName, btnElement) {
    const container = btnElement.closest('.content-tab-bar') || btnElement.parentElement;
    if (container) {
        container.querySelectorAll('.tab-btn').forEach(b => {
            b.classList.remove('btn-primary');
            b.classList.add('btn-secondary');
        });
        btnElement.classList.remove('btn-secondary');
        btnElement.classList.add('btn-primary');
    }

    document.querySelectorAll('.content-tab-panel').forEach(panel => {
        panel.classList.remove('active');
    });

    const targetPanel = document.getElementById('panel-' + tabName);
    if (targetPanel) {
        targetPanel.classList.add('active');
    }
}

function filterItemsByCategory(selector, category, btnElement) {
    if (btnElement && btnElement.parentElement) {
        btnElement.parentElement.querySelectorAll('.filter-chip').forEach(c => c.classList.remove('active'));
        btnElement.classList.add('active');
    }

    document.querySelectorAll(selector).forEach(item => {
        const itemCat = item.getAttribute('data-category');
        item.style.display = (category === 'all' || itemCat === category) ? '' : 'none';
    });
}

function filterGalleryItems(category, btnElement) {
    filterItemsByCategory('.gallery-item', category, btnElement);
}

function filterVideoItems(category, btnElement) {
    filterItemsByCategory('.video-card-item', category, btnElement);
}

function playLectureVideo(title, speaker, duration) {
    const modalTitle = document.getElementById('videoModalTitle');
    const modalSpeaker = document.getElementById('videoModalSpeaker');
    if (modalTitle) modalTitle.textContent = title;
    if (modalSpeaker) modalSpeaker.textContent = speaker + ' • Duration: ' + duration;
    openModal('videoPlayerModal');
}

function openGalleryLightbox(title, tag, imgSrc) {
    const lightboxTitle = document.getElementById('lightboxTitle');
    const lightboxTag = document.getElementById('lightboxTag');
    const lightboxImg = document.getElementById('lightboxImg');
    if (lightboxTitle) lightboxTitle.textContent = title;
    if (lightboxTag) lightboxTag.textContent = tag;
    if (lightboxImg) lightboxImg.src = imgSrc;
    openModal('galleryLightboxModal');
}
