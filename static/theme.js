/**
 * MediNova Permanent Dark Theme Engine
 * Clinical Medical AI Platform
 * Enforces permanent dark theme across all views and sessions.
 */
(function () {
    'use strict';

    function enforceDarkTheme() {
        document.documentElement.setAttribute('data-theme', 'dark');
        try {
            localStorage.removeItem('medinova_theme');
        } catch (e) {}

        // Remove any legacy toggle buttons or empty spaces if present in DOM
        var legacyButtons = document.querySelectorAll('.theme-toggle-btn, #themeToggleBtn, [data-theme-toggle]');
        legacyButtons.forEach(function (btn) {
            btn.remove();
        });
    }

    // Apply immediately to prevent flash
    enforceDarkTheme();

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', enforceDarkTheme);
    } else {
        enforceDarkTheme();
    }

    // Guard against stale storage events attempting to set light mode
    window.addEventListener('storage', function (e) {
        if (e.key === 'medinova_theme') {
            enforceDarkTheme();
        }
    });
})();
