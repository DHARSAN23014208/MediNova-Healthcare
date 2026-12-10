/**
 * MediNova Real-Time AI Chat Assistant & Clinical Decision Support Copilot
 * Version: 4.0 (ChatGPT / Gemini-Style Streaming AI Assistant)
 * Powered by Google Gemini 3.8 Flash via Flask Server-Sent Events (SSE)
 */

(function () {
    'use strict';

    if (window.__MEDINOVA_CHATBOT_V4_INITIALIZED__) return;
    window.__MEDINOVA_CHATBOT_V4_INITIALIZED__ = true;

    // Remove legacy chatbot container if present
    const legacyEl = document.getElementById('medinova-chatbot-root') || document.querySelector('.mn-fab');
    if (legacyEl && legacyEl.parentNode) {
        try { legacyEl.parentNode.removeChild(legacyEl); } catch (e) {}
    }

    const STORAGE_KEY = 'medinova_ai_sessions_v4';
    const ACTIVE_SESSION_KEY = 'medinova_ai_active_session_id';

    // State
    let sessions = [];
    let activeSessionId = null;
    let isGenerating = false;
    let activeAbortController = null;
    let isSidebarOpen = false;
    let isMaximized = false;
    let userScrolledUp = false;

    // DOM Elements Cache
    let dom = {};

    /* ==========================================================================
       1. SESSION & STORAGE MANAGEMENT
       ========================================================================== */

    function loadSessions() {
        try {
            const raw = localStorage.getItem(STORAGE_KEY);
            sessions = raw ? JSON.parse(raw) : [];
            if (!Array.isArray(sessions)) sessions = [];
        } catch (e) {
            sessions = [];
        }

        activeSessionId = localStorage.getItem(ACTIVE_SESSION_KEY);
        if (!activeSessionId || !sessions.find(s => s.id === activeSessionId)) {
            if (sessions.length > 0) {
                activeSessionId = sessions[0].id;
            } else {
                createNewSession(false);
            }
        }
    }

    function saveSessions() {
        try {
            localStorage.setItem(STORAGE_KEY, JSON.stringify(sessions));
            if (activeSessionId) {
                localStorage.setItem(ACTIVE_SESSION_KEY, activeSessionId);
            }
        } catch (e) {
            console.warn('[MediNova AI] Could not save sessions to localStorage:', e);
        }
    }

    function getActiveSession() {
        return sessions.find(s => s.id === activeSessionId) || sessions[0];
    }

    function createNewSession(autoFocus = true) {
        const newSession = {
            id: 'session_' + Date.now() + '_' + Math.random().toString(36).substring(2, 7),
            title: 'New Consultation',
            createdAt: Date.now(),
            updatedAt: Date.now(),
            messages: []
        };
        sessions.unshift(newSession);
        activeSessionId = newSession.id;
        saveSessions();
        renderSidebar();
        renderActiveMessages();
        if (autoFocus && dom.textarea) {
            dom.textarea.focus();
        }
        return newSession;
    }

    function deleteSession(sessionId, e) {
        if (e) e.stopPropagation();
        sessions = sessions.filter(s => s.id !== sessionId);
        if (activeSessionId === sessionId) {
            if (sessions.length > 0) {
                activeSessionId = sessions[0].id;
            } else {
                createNewSession(false);
            }
        }
        saveSessions();
        renderSidebar();
        renderActiveMessages();
    }

    function generateTitleFromMessage(text) {
        if (!text) return 'Consultation';
        let clean = text.replace(/[^a-zA-Z0-9\s]/g, '').trim();
        const words = clean.split(/\s+/).slice(0, 5);
        if (words.length === 0 || !words[0]) return 'Clinical Inquiry';
        let title = words.join(' ');
        return title.charAt(0).toUpperCase() + title.slice(1);
    }

    /* ==========================================================================
       2. MARKDOWN & CODE RENDERING ENGINE
       ========================================================================== */

    function escapeHtml(str) {
        return (str || '')
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;')
            .replace(/'/g, '&#39;');
    }

    function renderMarkdown(raw) {
        if (!raw) return '';

        // Extract fenced code blocks first to protect them from regex replacements
        const codeBlocks = [];
        let text = raw.replace(/```([a-zA-Z0-9_-]*)\n([\s\S]*?)```/g, function (match, lang, code) {
            const index = codeBlocks.length;
            codeBlocks.push({ lang: lang || 'text', code: code });
            return `__CODE_BLOCK_${index}__`;
        });

        // Basic HTML escape for all non-code text
        text = escapeHtml(text);

        // Headings
        text = text.replace(/^#### (.*$)/gim, '<h5 class="mn-ai-h5">$1</h5>');
        text = text.replace(/^### (.*$)/gim, '<h4 class="mn-ai-h4">$1</h4>');
        text = text.replace(/^## (.*$)/gim, '<h3 class="mn-ai-h3">$1</h3>');

        // Horizontal rules
        text = text.replace(/^---$/gim, '<hr class="mn-ai-hr">');

        // Bold & Italic
        text = text.replace(/\*\*\*(.*?)\*\*\*/g, '<strong><em>$1</em></strong>');
        text = text.replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>');
        text = text.replace(/\*(.*?)\*/g, '<em>$1</em>');
        text = text.replace(/~~(.*?)~~/g, '<del>$1</del>');

        // Inline code
        text = text.replace(/`([^`]+)`/g, '<code class="mn-ai-inline-code">$1</code>');

        // Tables support
        text = text.replace(/((\|[^\n]+\|\r?\n)((?:\|:?[-]+:?)+\|)(\r?\n(?:\|[^\n]+\|\r?\n?)*))/g, function (tableBlock) {
            const lines = tableBlock.trim().split('\n');
            if (lines.length < 2) return tableBlock;

            let html = '<div class="mn-ai-table-wrap"><table class="mn-ai-table">';
            // Header
            const headers = lines[0].split('|').filter((c, i, a) => i > 0 && i < a.length - 1);
            html += '<thead><tr>';
            headers.forEach(h => html += `<th>${h.trim()}</th>`);
            html += '</tr></thead><tbody>';

            // Rows (skipping divider line lines[1])
            for (let i = 2; i < lines.length; i++) {
                const line = lines[i].trim();
                if (!line) continue;
                const cells = line.split('|').filter((c, idx, a) => idx > 0 && idx < a.length - 1);
                html += '<tr>';
                cells.forEach(c => html += `<td>${c.trim()}</td>`);
                html += '</tr>';
            }
            html += '</tbody></table></div>';
            return html;
        });

        // Unordered lists (- or *)
        text = text.replace(/(?:^|\n)[-\*]\s+(.*)(?=\n[-\*]\s+|\n\n|$)/gim, function (match, item) {
            return `\n<li class="mn-ai-li">${item}</li>`;
        });
        text = text.replace(/(<li class="mn-ai-li">[\s\S]*?<\/li>)/gim, '<ul class="mn-ai-ul">$1</ul>');

        // Ordered lists (1. 2. etc.)
        text = text.replace(/(?:^|\n)\d+\.\s+(.*)(?=\n\d+\.\s+|\n\n|$)/gim, function (match, item) {
            return `\n<li class="mn-ai-oli">${item}</li>`;
        });
        text = text.replace(/(<li class="mn-ai-oli">[\s\S]*?<\/li>)/gim, '<ol class="mn-ai-ol">$1</ol>');

        // Links [Label](url) with strict scheme sanitization (Finding F-09)
        text = text.replace(/\[([^\]]+)\]\(([^)]+)\)/g, function (match, label, rawUrl) {
            var trimmed = (rawUrl || '').trim();
            // Allow only safe schemes: http://, https://, or root-relative paths /...
            var isSafe = /^https?:\/\//i.test(trimmed) || /^\/(?!\/)/.test(trimmed);
            if (!isSafe) {
                // Disarm javascript:, data:, vbscript: and render as safe text
                return '<span>' + label + ' (' + escapeHtml(trimmed) + ')</span>';
            }
            var isExternal = /^https?:\/\//i.test(trimmed);
            var targetAttr = isExternal ? ' target="_blank" rel="noopener noreferrer"' : ' target="_self"';
            return '<a href="' + escapeHtml(trimmed) + '" class="mn-ai-link"' + targetAttr + '>' + label + '</a>';
        });

        // Paragraph line breaks
        text = text.replace(/\n\n+/g, '</p><p class="mn-ai-p">');
        text = text.replace(/\n/g, '<br>');

        // Re-inject fenced code blocks with Copy Button
        codeBlocks.forEach((item, index) => {
            const escapedCode = escapeHtml(item.code);
            const blockHtml = `
                <div class="mn-ai-codeblock">
                    <div class="mn-ai-codeheader">
                        <span class="mn-ai-codelang">${escapeHtml(item.lang || 'code')}</span>
                        <button type="button" class="mn-ai-copycode-btn" onclick="window.__mnCopyCode(this)">
                            <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="9" y="9" width="13" height="13" rx="2" ry="2"></rect><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"></path></svg>
                            <span>Copy Code</span>
                        </button>
                    </div>
                    <pre><code class="language-${escapeHtml(item.lang)}">${escapedCode}</code></pre>
                </div>
            `;
            text = text.replace(`__CODE_BLOCK_${index}__`, blockHtml);
        });

        return `<p class="mn-ai-p">${text}</p>`;
    }

    // Global copy helpers for HTML buttons
    window.__mnCopyCode = function (btn) {
        const codeEl = btn.closest('.mn-ai-codeblock').querySelector('code');
        if (!codeEl) return;
        const text = codeEl.innerText || codeEl.textContent;
        navigator.clipboard.writeText(text).then(() => {
            const span = btn.querySelector('span');
            const orig = span.textContent;
            span.textContent = 'Copied! ✓';
            btn.classList.add('copied');
            setTimeout(() => {
                span.textContent = orig;
                btn.classList.remove('copied');
            }, 2000);
        }).catch(err => console.error('Copy failed:', err));
    };

    window.__mnCopyMessage = function (btn, messageId) {
        const session = getActiveSession();
        const msg = session.messages.find(m => m.id === messageId);
        if (!msg) return;
        navigator.clipboard.writeText(msg.content).then(() => {
            const span = btn.querySelector('span');
            const orig = span ? span.textContent : '';
            if (span) span.textContent = 'Copied! ✓';
            btn.classList.add('copied');
            setTimeout(() => {
                if (span) span.textContent = orig;
                btn.classList.remove('copied');
            }, 2000);
        }).catch(err => console.error('Copy failed:', err));
    };

    window.__mnRetryLast = function () {
        const session = getActiveSession();
        if (!session || session.messages.length === 0) return;
        
        // Find last user message
        let lastUserIdx = -1;
        for (let i = session.messages.length - 1; i >= 0; i--) {
            if (session.messages[i].role === 'user') {
                lastUserIdx = i;
                break;
            }
        }
        if (lastUserIdx === -1) return;

        const lastUserPrompt = session.messages[lastUserIdx].content;
        // Truncate to that point
        session.messages = session.messages.slice(0, lastUserIdx);
        saveSessions();
        renderActiveMessages();
        sendUserMessage(lastUserPrompt);
    };

    /* ==========================================================================
       3. INJECT STYLESHEET (DARK THEME & RESPONSIVE)
       ========================================================================== */

    function injectStyles() {
        if (document.getElementById('medinova-ai-chat-styles')) return;

        const style = document.createElement('style');
        style.id = 'medinova-ai-chat-styles';
        style.textContent = `
            /* Floating Action Button Launcher — Glowing Robot Orb */
            .mn-ai-fab {
                position: fixed !important;
                bottom: 24px !important;
                right: 24px !important;
                z-index: 2147483640 !important;
                width: 62px !important;
                height: 62px !important;
                padding: 0 !important;
                display: flex !important;
                align-items: center !important;
                justify-content: center !important;
                background: radial-gradient(circle at 30% 25%, #1d2248 0%, #0b0e1e 75%) !important;
                color: #FFFFFF !important;
                border: 1.5px solid rgba(139, 92, 246, 0.72) !important;
                border-radius: 50% !important;
                font-family: -apple-system, BlinkMacSystemFont, "Plus Jakarta Sans", "Inter", "Segoe UI", sans-serif !important;
                cursor: pointer !important;
                box-shadow: 0 0 26px rgba(139, 92, 246, 0.45), 0 0 12px rgba(56, 189, 248, 0.28), 0 10px 28px rgba(0, 0, 0, 0.75) !important;
                transition: transform 0.28s cubic-bezier(0.22, 1, 0.36, 1), box-shadow 0.28s ease !important;
                user-select: none !important;
            }
            .mn-ai-fab:hover {
                transform: translateY(-3px) scale(1.06) !important;
                border-color: rgba(167, 139, 250, 0.95) !important;
                box-shadow: 0 0 34px rgba(139, 92, 246, 0.7), 0 0 16px rgba(56, 189, 248, 0.45), 0 14px 36px rgba(0, 0, 0, 0.85) !important;
            }
            .mn-ai-fab-dot {
                position: absolute;
                top: 2px;
                right: 2px;
                width: 12px;
                height: 12px;
                border-radius: 50%;
                background: linear-gradient(135deg, #c084fc, #8b5cf6);
                border: 2px solid #0b0e1e;
                box-shadow: 0 0 10px rgba(192, 132, 252, 0.9);
                animation: mnPulse 2s infinite ease-in-out;
            }
            @keyframes mnPulse {
                0%, 100% { opacity: 1; transform: scale(1); }
                50% { opacity: 0.65; transform: scale(0.88); }
            }

            /* Main Chat Panel Container */
            .mn-ai-panel {
                position: fixed !important;
                bottom: 98px !important;
                right: 24px !important;
                width: 390px !important;
                max-width: calc(100vw - 32px) !important;
                height: 590px !important;
                max-height: calc(100vh - 122px) !important;
                background: linear-gradient(165deg, #10142a 0%, #090b18 58%, #120d26 100%) !important;
                border: 1px solid rgba(139, 92, 246, 0.28) !important;
                border-radius: 22px !important;
                display: flex !important;
                flex-direction: column !important;
                box-shadow: 0 24px 64px rgba(0, 0, 0, 0.88), 0 0 40px rgba(99, 102, 241, 0.16) !important;
                z-index: 2147483641 !important;
                overflow: hidden !important;
                font-family: -apple-system, BlinkMacSystemFont, "Plus Jakarta Sans", "Inter", "Segoe UI", sans-serif !important;
                opacity: 0;
                transform: translateY(20px) scale(0.97);
                pointer-events: none;
                transition: opacity 0.28s cubic-bezier(0.22, 1, 0.36, 1), transform 0.28s cubic-bezier(0.22, 1, 0.36, 1);
            }
            .mn-ai-panel.open {
                opacity: 1 !important;
                transform: translateY(0) scale(1) !important;
                pointer-events: auto !important;
            }
            .mn-ai-panel.maximized {
                width: 820px !important;
                height: 84vh !important;
                max-height: 84vh !important;
            }

            /* Header */
            .mn-ai-header {
                display: flex;
                align-items: center;
                justify-content: space-between;
                padding: 15px 18px;
                background: rgba(16, 20, 42, 0.72);
                backdrop-filter: blur(12px);
                border-bottom: 1px solid rgba(148, 163, 184, 0.14);
                flex-shrink: 0;
            }
            .mn-ai-header-left {
                display: flex;
                align-items: center;
                gap: 11px;
            }
            .mn-ai-brand-cross {
                width: 38px;
                height: 38px;
                border-radius: 50%;
                background: radial-gradient(circle at 30% 30%, #60a5fa 0%, #6366f1 55%, #4f46e5 100%);
                display: inline-flex;
                align-items: center;
                justify-content: center;
                box-shadow: 0 0 16px rgba(99, 102, 241, 0.55);
                flex-shrink: 0;
            }
            .mn-ai-icon-btn {
                background: transparent;
                border: 1px solid transparent;
                color: rgba(226, 232, 240, 0.78);
                width: 30px;
                height: 30px;
                border-radius: 9999px;
                display: inline-flex;
                align-items: center;
                justify-content: center;
                cursor: pointer;
                transition: all 0.2s ease;
                padding: 0;
            }
            .mn-ai-icon-btn:hover {
                color: #FFFFFF;
                border-color: rgba(148, 163, 184, 0.2);
                background: rgba(255, 255, 255, 0.08);
            }
            .mn-ai-title-wrap {
                display: flex;
                flex-direction: column;
                gap: 1px;
            }
            .mn-ai-title {
                font-size: 15px;
                font-weight: 700;
                color: #FFFFFF;
                letter-spacing: -0.01em;
                line-height: 1.2;
            }
            .mn-ai-badge {
                display: inline-flex;
                align-items: center;
                gap: 5px;
                font-size: 11.5px;
                color: #94A3B8;
                font-family: inherit;
                letter-spacing: 0.01em;
            }
            .mn-ai-badge-pulse {
                width: 6px;
                height: 6px;
                border-radius: 50%;
                background: #38BDF8;
                box-shadow: 0 0 6px rgba(56, 189, 248, 0.8);
                display: none;
            }
            .mn-ai-header-right {
                display: flex;
                align-items: center;
                gap: 4px;
            }

            /* Layout Body (Sidebar + Messages View) */
            .mn-ai-body {
                flex: 1;
                display: flex;
                overflow: hidden;
                position: relative;
                background: transparent;
            }

            /* History Sidebar Drawer */
            .mn-ai-sidebar {
                position: absolute;
                top: 0;
                left: 0;
                width: 260px;
                height: 100%;
                background: #121212;
                border-right: 1px solid rgba(205, 203, 202, 0.12);
                z-index: 10;
                transform: translateX(-100%);
                transition: transform 0.25s cubic-bezier(0.22, 1, 0.36, 1);
                display: flex;
                flex-direction: column;
            }
            .mn-ai-sidebar.open {
                transform: translateX(0);
            }
            .mn-ai-sidebar-header {
                padding: 12px;
                border-bottom: 1px solid rgba(205, 203, 202, 0.12);
            }
            .mn-ai-newchat-btn {
                width: 100%;
                display: flex;
                align-items: center;
                justify-content: center;
                gap: 8px;
                padding: 9px 14px;
                background: #D41514;
                border: 1px solid #D41514;
                color: #FFFFFF;
                border-radius: 9999px;
                font-size: 13px;
                font-weight: 600;
                cursor: pointer;
                transition: all 0.2s ease;
            }
            .mn-ai-newchat-btn:hover {
                background: #161616;
                box-shadow: 0 2px 8px rgba(0, 0, 0, 0.4);
            }
            .mn-ai-session-list {
                flex: 1;
                overflow-y: auto;
                padding: 10px 8px;
                display: flex;
                flex-direction: column;
                gap: 4px;
            }
            .mn-ai-session-item {
                display: flex;
                align-items: center;
                justify-content: space-between;
                padding: 9px 12px;
                border-radius: 8px;
                color: #8C8A89;
                font-size: 12.5px;
                cursor: pointer;
                transition: all 0.18s ease;
                border: 1px solid transparent;
            }
            .mn-ai-session-item:hover {
                background: rgba(205, 203, 202, 0.06);
                color: #CDCBCA;
            }
            .mn-ai-session-item.active {
                background: rgba(205, 203, 202, 0.12);
                color: #FFFFFF;
                font-weight: 600;
                border-color: rgba(212, 21, 20, 0.4);
                box-shadow: 0 1px 4px rgba(0, 0, 0, 0.5);
            }
            .mn-ai-session-title {
                white-space: nowrap;
                overflow: hidden;
                text-overflow: ellipsis;
                max-width: 175px;
            }
            .mn-ai-session-del {
                opacity: 0;
                background: transparent;
                border: none;
                color: #8C8A89;
                cursor: pointer;
                padding: 2px 4px;
                font-size: 12px;
                transition: all 0.18s ease;
            }
            .mn-ai-session-item:hover .mn-ai-session-del {
                opacity: 1;
            }
            .mn-ai-session-del:hover {
                color: #D41514;
            }

            /* Messages Thread */
            .mn-ai-messages-wrap {
                flex: 1;
                display: flex;
                flex-direction: column;
                overflow-y: auto;
                padding: 20px 18px 14px 18px;
                gap: 16px;
                scroll-behavior: smooth;
                background: transparent;
            }

            /* Welcome Screen / Greeting + Action Pills */
            .mn-ai-welcome {
                display: flex;
                flex-direction: column;
                align-items: flex-start;
                justify-content: flex-start;
                gap: 18px;
                padding: 4px 0;
            }
            .mn-ai-greet-row {
                display: flex;
                align-items: flex-start;
                gap: 12px;
                width: 100%;
            }
            .mn-ai-bot-avatar {
                width: 54px;
                height: 54px;
                border-radius: 50%;
                background: radial-gradient(circle at 30% 25%, #232856 0%, #0d1024 78%);
                border: 1.5px solid rgba(139, 92, 246, 0.65);
                box-shadow: 0 0 22px rgba(139, 92, 246, 0.42), 0 0 10px rgba(56, 189, 248, 0.22);
                display: flex;
                align-items: center;
                justify-content: center;
                flex-shrink: 0;
            }
            .mn-ai-greet-bubble {
                position: relative;
                background: rgba(33, 37, 68, 0.72);
                border: 1px solid rgba(148, 163, 184, 0.16);
                border-radius: 16px;
                padding: 13px 16px;
                color: #F8FAFC;
                font-size: 14px;
                line-height: 1.5;
                box-shadow: 0 8px 24px rgba(0, 0, 0, 0.35);
                flex: 1;
            }
            .mn-ai-greet-bubble strong {
                display: block;
                font-weight: 600;
                margin-bottom: 2px;
            }
            .mn-ai-chips-grid {
                display: flex;
                flex-direction: column;
                gap: 10px;
                align-items: flex-start;
                width: 100%;
                padding-left: 4px;
            }
            .mn-ai-chip {
                display: inline-flex;
                align-items: center;
                gap: 10px;
                background: rgba(22, 26, 50, 0.78);
                border: 1px solid rgba(148, 163, 184, 0.16);
                color: #E2E8F0;
                border-radius: 9999px;
                padding: 10px 18px;
                font-size: 13px;
                font-weight: 500;
                cursor: pointer;
                transition: all 0.22s cubic-bezier(0.22, 1, 0.36, 1);
                user-select: none;
                text-decoration: none;
            }
            .mn-ai-chip:hover {
                border-color: rgba(139, 92, 246, 0.65);
                background: rgba(34, 39, 74, 0.92);
                color: #FFFFFF;
                transform: translateX(3px);
                box-shadow: 0 4px 16px rgba(99, 102, 241, 0.25);
            }

            /* Message Bubbles */
            .mn-ai-message {
                display: flex;
                flex-direction: column;
                max-width: 88%;
                animation: mnFadeIn 0.25s ease;
            }
            @keyframes mnFadeIn {
                from { opacity: 0; transform: translateY(6px); }
                to { opacity: 1; transform: translateY(0); }
            }
            .mn-ai-message--user {
                align-self: flex-end;
            }
            .mn-ai-message--assistant {
                align-self: flex-start;
                max-width: 95%;
            }

            .mn-ai-bubble-user {
                background: linear-gradient(135deg, #3b82f6 0%, #7c3aed 100%);
                border: 1px solid rgba(167, 139, 250, 0.35);
                color: #FFFFFF;
                border-radius: 16px 16px 4px 16px;
                padding: 10px 15px;
                font-size: 13.5px;
                line-height: 1.5;
                word-break: break-word;
                box-shadow: 0 4px 14px rgba(99, 102, 241, 0.35);
            }

            .mn-ai-bubble-assistant {
                background: rgba(24, 28, 52, 0.88);
                border: 1px solid rgba(139, 92, 246, 0.22);
                color: #F1F5F9;
                border-radius: 4px 16px 16px 16px;
                padding: 13px 15px;
                font-size: 13.5px;
                line-height: 1.6;
                word-break: break-word;
                box-shadow: 0 8px 24px rgba(0, 0, 0, 0.45), inset 0 1px 0 rgba(255, 255, 255, 0.06);
                position: relative;
            }

            /* Streaming Cursor Blinker */
            .mn-ai-cursor {
                display: inline-block;
                width: 7px;
                height: 14px;
                background: #38BDF8;
                margin-left: 4px;
                vertical-align: middle;
                animation: mnBlink 0.8s infinite;
            }
            @keyframes mnBlink {
                0%, 100% { opacity: 1; }
                50% { opacity: 0; }
            }

            /* Message Markdown Elements */
            .mn-ai-p { margin: 0 0 10px 0; color: #F1F5F9; }
            .mn-ai-p:last-child { margin-bottom: 0; }
            .mn-ai-h3 { font-size: 15px; color: #FFFFFF; margin: 12px 0 6px 0; font-weight: 700; }
            .mn-ai-h4 { font-size: 14px; color: #FFFFFF; margin: 10px 0 4px 0; font-weight: 600; }
            .mn-ai-h5 { font-size: 13px; color: #F8FAFC; margin: 8px 0 4px 0; font-weight: 600; }
            .mn-ai-hr { border: none; border-top: 1px solid rgba(255, 255, 255, 0.12); margin: 12px 0; }
            .mn-ai-ul, .mn-ai-ol { margin: 6px 0 10px 20px; padding: 0; }
            .mn-ai-li, .mn-ai-oli { margin-bottom: 4px; line-height: 1.5; color: #E2E8F0; }
            .mn-ai-inline-code {
                background: rgba(255, 255, 255, 0.09);
                color: #7DD3FC;
                padding: 2px 5px;
                border-radius: 4px;
                font-family: ui-monospace, Menlo, Consolas, monospace;
                font-size: 12px;
            }
            .mn-ai-link {
                color: #38BDF8;
                text-decoration: underline;
                font-weight: 600;
                transition: color 0.15s ease;
            }
            .mn-ai-link:hover { color: #7DD3FC; }

            /* Code Block */
            .mn-ai-codeblock {
                background: #121212;
                border: 1px solid rgba(0, 0, 0, 0.4);
                border-radius: 8px;
                overflow: hidden;
                margin: 10px 0;
            }
            .mn-ai-codeheader {
                display: flex;
                align-items: center;
                justify-content: space-between;
                padding: 5px 12px;
                background: #161616;
                border-bottom: 1px solid rgba(205, 203, 202, 0.12);
            }
            .mn-ai-codelang {
                font-family: ui-monospace, Menlo, Consolas, monospace;
                font-size: 11px;
                color: rgba(255, 255, 255, 0.7);
                text-transform: uppercase;
            }
            .mn-ai-copycode-btn {
                background: transparent;
                border: none;
                color: rgba(255, 255, 255, 0.7);
                font-size: 11px;
                display: inline-flex;
                align-items: center;
                gap: 5px;
                cursor: pointer;
                transition: color 0.15s ease;
            }
            .mn-ai-copycode-btn:hover { color: #FFFFFF; }
            .mn-ai-copycode-btn.copied { color: #86EFAC; }
            .mn-ai-codeblock pre {
                margin: 0;
                padding: 12px;
                overflow-x: auto;
                font-family: ui-monospace, Menlo, Consolas, monospace;
                font-size: 12px;
                line-height: 1.5;
                color: #FFFFFF;
            }

            /* Tables */
            .mn-ai-table-wrap {
                overflow-x: auto;
                margin: 10px 0;
            }
            .mn-ai-table {
                width: 100%;
                border-collapse: collapse;
                font-size: 12px;
                text-align: left;
            }
            .mn-ai-table th {
                background: #121212;
                color: #CDCBCA;
                padding: 8px 10px;
                border: 1px solid rgba(205, 203, 202, 0.12);
                font-weight: 600;
            }
            .mn-ai-table td {
                padding: 8px 10px;
                border: 1px solid rgba(205, 203, 202, 0.08);
                color: #CDCBCA;
            }
            .mn-ai-table tr:nth-child(even) {
                background: rgba(205, 203, 202, 0.03);
            }

            /* Message Footer Actions (Copy, Retry, Timestamp) */
            .mn-ai-msg-footer {
                display: flex;
                align-items: center;
                justify-content: flex-end;
                gap: 8px;
                margin-top: 6px;
                padding: 0 4px;
            }
            .mn-ai-action-btn {
                background: transparent;
                border: none;
                color: #8C8A89;
                font-size: 11.5px;
                cursor: pointer;
                display: inline-flex;
                align-items: center;
                gap: 4px;
                transition: color 0.15s ease;
                padding: 2px 4px;
                border-radius: 4px;
            }
            .mn-ai-action-btn:hover {
                color: #CDCBCA;
            }
            .mn-ai-action-btn.copied {
                color: #16A34A;
            }
            .mn-ai-time {
                font-size: 11px;
                color: #8C8A89;
                font-family: ui-monospace, Menlo, Consolas, monospace;
            }

            /* Action Buttons (Suggested routes like /heart, /contact) */
            .mn-ai-actions-row {
                display: flex;
                flex-wrap: wrap;
                gap: 6px;
                margin-top: 10px;
            }
            .mn-ai-route-btn {
                background: #121212;
                border: 1px solid rgba(205, 203, 202, 0.16);
                color: #CDCBCA;
                font-size: 12px;
                font-weight: 600;
                padding: 5px 12px;
                border-radius: 9999px;
                text-decoration: none;
                transition: all 0.2s ease;
                display: inline-flex;
                align-items: center;
                gap: 5px;
            }
            .mn-ai-route-btn:hover {
                background: #121212;
                color: #FFFFFF;
                box-shadow: 0 2px 6px rgba(0, 0, 0, 0.35);
            }

            /* Typing Indicator Dots */
            .mn-ai-typing {
                display: flex;
                align-items: center;
                gap: 5px;
                padding: 10px 14px;
            }
            .mn-ai-typing-dot {
                width: 6px;
                height: 6px;
                border-radius: 50%;
                background: #38BDF8;
                animation: mnTypingDot 1.4s infinite ease-in-out;
            }
            .mn-ai-typing-dot:nth-child(2) { animation-delay: 0.2s; }
            .mn-ai-typing-dot:nth-child(3) { animation-delay: 0.4s; }
            @keyframes mnTypingDot {
                0%, 60%, 100% { transform: translateY(0); opacity: 0.35; }
                30% { transform: translateY(-5px); opacity: 1; }
            }

            /* Input Zone */
            .mn-ai-input-zone {
                padding: 12px 16px 14px 16px;
                background: rgba(10, 12, 26, 0.92);
                border-top: 1px solid rgba(148, 163, 184, 0.12);
                display: flex;
                flex-direction: column;
                gap: 6px;
                flex-shrink: 0;
            }
            .mn-ai-input-wrap {
                display: flex;
                align-items: center;
                gap: 8px;
                background: rgba(20, 24, 46, 0.9);
                border: 1px solid rgba(148, 163, 184, 0.22);
                border-radius: 9999px;
                padding: 6px 6px 6px 16px;
                transition: border-color 0.2s ease, box-shadow 0.2s ease;
            }
            .mn-ai-input-wrap:focus-within {
                border-color: rgba(139, 92, 246, 0.72);
                box-shadow: 0 0 0 3px rgba(139, 92, 246, 0.16);
            }
            .mn-ai-textarea {
                flex: 1;
                background: transparent;
                border: none;
                outline: none;
                color: #F4F5F7;
                font-family: inherit;
                font-size: 13.5px;
                line-height: 1.45;
                resize: none;
                max-height: 100px;
                min-height: 22px;
                padding: 4px 0;
            }
            .mn-ai-textarea::placeholder {
                color: #94A3B8;
            }
            .mn-ai-send-btn {
                width: 36px;
                height: 36px;
                border-radius: 50%;
                border: none;
                background: linear-gradient(135deg, #38bdf8 0%, #8b5cf6 100%);
                color: #FFFFFF;
                display: inline-flex;
                align-items: center;
                justify-content: center;
                cursor: pointer;
                transition: all 0.2s ease;
                flex-shrink: 0;
                box-shadow: 0 0 14px rgba(139, 92, 246, 0.45);
            }
            .mn-ai-send-btn:disabled {
                background: linear-gradient(135deg, rgba(56, 189, 248, 0.35), rgba(139, 92, 246, 0.35));
                color: rgba(255, 255, 255, 0.65);
                cursor: not-allowed;
                box-shadow: none;
            }
            .mn-ai-send-btn:not(:disabled):hover {
                transform: scale(1.06);
                box-shadow: 0 0 20px rgba(139, 92, 246, 0.75);
            }

            /* Stop Button */
            .mn-ai-stop-btn {
                background: rgba(212, 21, 20, 0.15);
                border: 1px solid #D41514;
                color: #D41514;
                font-size: 12px;
                font-weight: 600;
                padding: 5px 12px;
                border-radius: 9999px;
                cursor: pointer;
                display: inline-flex;
                align-items: center;
                gap: 6px;
                align-self: center;
                transition: all 0.2s ease;
            }
            .mn-ai-stop-btn:hover {
                background: #D41514;
                color: #FFFFFF;
                box-shadow: 0 2px 8px rgba(220, 38, 38, 0.2);
            }

            .mn-ai-footer-note {
                font-size: 10.5px;
                color: #8C8A89;
                text-align: center;
                line-height: 1.3;
            }

            /* Mobile Responsiveness */
            @media (max-width: 640px) {
                .mn-ai-panel {
                    bottom: 0 !important;
                    right: 0 !important;
                    width: 100vw !important;
                    height: 100vh !important;
                    max-height: 100vh !important;
                    border-radius: 0 !important;
                    border: none !important;
                }
                .mn-ai-fab {
                    bottom: 16px !important;
                    right: 16px !important;
                }
            }
        `;
        document.head.appendChild(style);
    }

    /* ==========================================================================
       4. CONSTRUCT HTML DOM STRUCTURE
       ========================================================================== */

    const ROBOT_AVATAR_SVG = `
        <svg viewBox="0 0 64 64" width="38" height="38" fill="none" xmlns="http://www.w3.org/2000/svg">
            <defs>
                <linearGradient id="mnBotHead" x1="16" y1="14" x2="48" y2="52" gradientUnits="userSpaceOnUse">
                    <stop offset="0%" stop-color="#FFFFFF"/>
                    <stop offset="100%" stop-color="#C7D2FE"/>
                </linearGradient>
                <linearGradient id="mnBotVisor" x1="20" y1="24" x2="44" y2="38" gradientUnits="userSpaceOnUse">
                    <stop offset="0%" stop-color="#090D1F"/>
                    <stop offset="100%" stop-color="#171C3A"/>
                </linearGradient>
            </defs>
            <path d="M32 8V14" stroke="#60A5FA" stroke-width="2.5" stroke-linecap="round"/>
            <circle cx="32" cy="7" r="2.5" fill="#60A5FA"/>
            <rect x="13" y="26" width="5" height="10" rx="2.5" fill="#A5B4FC"/>
            <rect x="46" y="26" width="5" height="10" rx="2.5" fill="#A5B4FC"/>
            <rect x="16" y="14" width="32" height="27" rx="13.5" fill="url(#mnBotHead)"/>
            <rect x="20" y="20" width="24" height="15" rx="7.5" fill="url(#mnBotVisor)"/>
            <circle cx="27" cy="27.5" r="2.7" fill="#38BDF8"/>
            <circle cx="37" cy="27.5" r="2.7" fill="#38BDF8"/>
            <path d="M22 45C22 42.5 26.5 41 32 41C37.5 41 42 42.5 42 45V53H22V45Z" fill="url(#mnBotHead)"/>
        </svg>
    `;

    function createDOM() {
        // FAB Button (Glowing Robot Orb)
        const fab = document.createElement('button');
        fab.className = 'mn-ai-fab';
        fab.setAttribute('aria-label', 'Open MediNova AI Assistant');
        fab.innerHTML = `
            <span class="mn-ai-fab-dot"></span>
            ${ROBOT_AVATAR_SVG}
        `;
        document.body.appendChild(fab);

        // Main Panel
        const panel = document.createElement('div');
        panel.className = 'mn-ai-panel';
        panel.setAttribute('role', 'dialog');
        panel.setAttribute('aria-label', 'MediNova Clinical AI Assistant');
        panel.innerHTML = `
            <!-- Panel Header -->
            <div class="mn-ai-header">
                <div class="mn-ai-header-left">
                    <div class="mn-ai-brand-cross" aria-hidden="true">
                        <svg width="20" height="20" viewBox="0 0 24 24" fill="none">
                            <path d="M12 5V19M5 12H19" stroke="#FFFFFF" stroke-width="3.2" stroke-linecap="round"/>
                        </svg>
                    </div>
                    <div class="mn-ai-title-wrap">
                        <div class="mn-ai-title">MediNova AI</div>
                        <div class="mn-ai-badge" id="mnAiStatusBadge">
                            <span class="mn-ai-badge-pulse"></span>
                            <span id="mnAiModelLabel">Your Medical Assistant</span>
                        </div>
                    </div>
                </div>
                <div class="mn-ai-header-right">
                    <button type="button" class="mn-ai-icon-btn" id="mnAiSidebarToggle" title="Chat History" style="opacity:0.75;">
                        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                            <line x1="3" y1="12" x2="21" y2="12"></line>
                            <line x1="3" y1="6" x2="21" y2="6"></line>
                            <line x1="3" y1="18" x2="21" y2="18"></line>
                        </svg>
                    </button>
                    <button type="button" class="mn-ai-icon-btn" id="mnAiNewChatBtn" title="New Chat" style="opacity:0.75;">
                        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                            <line x1="12" y1="5" x2="12" y2="19"></line>
                            <line x1="5" y1="12" x2="19" y2="12"></line>
                        </svg>
                    </button>
                    <button type="button" class="mn-ai-icon-btn" id="mnAiMaximizeBtn" title="Minimize">
                        <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2">
                            <line x1="5" y1="12" x2="19" y2="12"></line>
                        </svg>
                    </button>
                    <button type="button" class="mn-ai-icon-btn" id="mnAiCloseBtn" title="Close Assistant">
                        <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2">
                            <line x1="18" y1="6" x2="6" y2="18"></line>
                            <line x1="6" y1="6" x2="18" y2="18"></line>
                        </svg>
                    </button>
                </div>
            </div>

            <!-- Panel Body -->
            <div class="mn-ai-body">
                <!-- Sidebar Sessions Drawer -->
                <div class="mn-ai-sidebar" id="mnAiSidebar">
                    <div class="mn-ai-sidebar-header">
                        <button type="button" class="mn-ai-newchat-btn" id="mnAiSidebarNewChat">
                            <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2">
                                <line x1="12" y1="5" x2="12" y2="19"></line>
                                <line x1="5" y1="12" x2="19" y2="12"></line>
                            </svg>
                            <span>Start New Chat</span>
                        </button>
                    </div>
                    <div class="mn-ai-session-list" id="mnAiSessionList"></div>
                </div>

                <!-- Messages Thread -->
                <div class="mn-ai-messages-wrap" id="mnAiMessagesWrap" role="log" aria-live="polite"></div>
            </div>

            <!-- Stop Generation Overlay (if streaming) -->
            <div id="mnAiStopContainer" style="display: none; padding: 6px 0; background: #080808; text-align: center; border-top: 1px solid rgba(255, 255, 255, 0.05);">
                <button type="button" class="mn-ai-stop-btn" id="mnAiStopBtn">
                    <svg width="12" height="12" viewBox="0 0 24 24" fill="currentColor">
                        <rect x="4" y="4" width="16" height="16" rx="2"></rect>
                    </svg>
                    <span>Stop Generating</span>
                </button>
            </div>

            <!-- Input Zone -->
            <div class="mn-ai-input-zone">
                <div class="mn-ai-input-wrap">
                    <textarea class="mn-ai-textarea" id="mnAiTextarea" placeholder="Type your message..." rows="1"></textarea>
                    <button type="button" class="mn-ai-send-btn" id="mnAiSendBtn" disabled title="Send message">
                        <svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor">
                            <path d="M2.01 21L23 12 2.01 3 2 10l15 2-15 2z"/>
                        </svg>
                    </button>
                </div>
            </div>
        `;
        document.body.appendChild(panel);

        // Cache references
        dom = {
            fab: fab,
            panel: panel,
            sidebar: panel.querySelector('#mnAiSidebar'),
            sidebarToggle: panel.querySelector('#mnAiSidebarToggle'),
            sidebarNewChat: panel.querySelector('#mnAiSidebarNewChat'),
            sessionList: panel.querySelector('#mnAiSessionList'),
            messagesWrap: panel.querySelector('#mnAiMessagesWrap'),
            textarea: panel.querySelector('#mnAiTextarea'),
            sendBtn: panel.querySelector('#mnAiSendBtn'),
            stopContainer: panel.querySelector('#mnAiStopContainer'),
            stopBtn: panel.querySelector('#mnAiStopBtn'),
            closeBtn: panel.querySelector('#mnAiCloseBtn'),
            maximizeBtn: panel.querySelector('#mnAiMaximizeBtn'),
            newChatBtn: panel.querySelector('#mnAiNewChatBtn'),
            statusBadge: panel.querySelector('#mnAiStatusBadge'),
            modelLabel: panel.querySelector('#mnAiModelLabel')
        };

        setupEventListeners();
    }

    /* ==========================================================================
       5. EVENT LISTENERS & UI INTERACTIONS
       ========================================================================== */

    function setupEventListeners() {
        // Toggle panel visibility
        dom.fab.addEventListener('click', togglePanel);
        dom.closeBtn.addEventListener('click', () => setPanelOpen(false));

        // Minimize button collapses panel (or double-click/shift for maximize)
        dom.maximizeBtn.addEventListener('click', () => {
            setPanelOpen(false);
        });

        // Sidebar toggle
        dom.sidebarToggle.addEventListener('click', () => {
            isSidebarOpen = !isSidebarOpen;
            dom.sidebar.classList.toggle('open', isSidebarOpen);
        });

        // New Chat buttons
        dom.newChatBtn.addEventListener('click', () => {
            createNewSession(true);
            if (isSidebarOpen) {
                isSidebarOpen = false;
                dom.sidebar.classList.remove('open');
            }
        });
        dom.sidebarNewChat.addEventListener('click', () => {
            createNewSession(true);
            isSidebarOpen = false;
            dom.sidebar.classList.remove('open');
        });

        // Textarea auto-resize and Enter handlers
        dom.textarea.addEventListener('input', () => {
            dom.textarea.style.height = 'auto';
            dom.textarea.style.height = Math.min(dom.textarea.scrollHeight, 110) + 'px';
            dom.sendBtn.disabled = !dom.textarea.value.trim() || isGenerating;
        });

        dom.textarea.addEventListener('keydown', (e) => {
            if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault();
                if (!dom.sendBtn.disabled) {
                    handleSendMessage();
                }
            }
        });

        // Send Button
        dom.sendBtn.addEventListener('click', handleSendMessage);

        // Stop Button
        dom.stopBtn.addEventListener('click', () => {
            if (activeAbortController) {
                activeAbortController.abort();
            }
        });

        // User scroll tracking to prevent fighting user's manual scroll-up
        dom.messagesWrap.addEventListener('scroll', () => {
            const distanceFromBottom = dom.messagesWrap.scrollHeight - dom.messagesWrap.scrollTop - dom.messagesWrap.clientHeight;
            userScrolledUp = distanceFromBottom > 70;
        });

        // Fetch backend AI status (keep "Your Medical Assistant" subtitle clean)
        fetch('/api/chat/status')
            .then(res => res.json())
            .then(data => {
                if (data && data.model && dom.statusBadge) {
                    dom.statusBadge.title = data.has_api_key
                        ? 'Active Clinical AI Model: ' + data.model
                        : 'Gemini API key required in .env';
                }
            })
            .catch(() => {});
    }

    function togglePanel() {
        const isOpen = dom.panel.classList.contains('open');
        setPanelOpen(!isOpen);
    }

    function setPanelOpen(open) {
        dom.panel.classList.toggle('open', open);
        if (open) {
            dom.textarea.focus();
            scrollToBottom();
        } else {
            if (isSidebarOpen) {
                isSidebarOpen = false;
                dom.sidebar.classList.remove('open');
            }
        }
    }

    function scrollToBottom() {
        if (userScrolledUp) return;
        dom.messagesWrap.scrollTop = dom.messagesWrap.scrollHeight;
    }

    /* ==========================================================================
       6. RENDERING SESSIONS & MESSAGES
       ========================================================================== */

    function renderSidebar() {
        dom.sessionList.innerHTML = '';
        sessions.forEach(sess => {
            const item = document.createElement('div');
            item.className = 'mn-ai-session-item' + (sess.id === activeSessionId ? ' active' : '');
            item.innerHTML = `
                <span class="mn-ai-session-title">${escapeHtml(sess.title || 'Consultation')}</span>
                <button type="button" class="mn-ai-session-del" title="Delete conversation">&times;</button>
            `;
            item.addEventListener('click', () => {
                activeSessionId = sess.id;
                isSidebarOpen = false;
                dom.sidebar.classList.remove('open');
                saveSessions();
                renderSidebar();
                renderActiveMessages();
            });
            const delBtn = item.querySelector('.mn-ai-session-del');
            delBtn.addEventListener('click', (e) => deleteSession(sess.id, e));
            dom.sessionList.appendChild(item);
        });
    }

    function renderActiveMessages() {
        const session = getActiveSession();
        dom.messagesWrap.innerHTML = '';

        if (!session || !session.messages || session.messages.length === 0) {
            renderWelcomeScreen();
            return;
        }

        session.messages.forEach(msg => {
            appendMessageToDOM(msg, false);
        });

        userScrolledUp = false;
        scrollToBottom();
    }

    function renderWelcomeScreen() {
        const welcome = document.createElement('div');
        welcome.className = 'mn-ai-welcome';
        welcome.innerHTML = `
            <div class="mn-ai-greet-row">
                <div class="mn-ai-bot-avatar" aria-hidden="true">
                    ${ROBOT_AVATAR_SVG}
                </div>
                <div class="mn-ai-greet-bubble">
                    <strong>Hello! 👋</strong>
                    How can I help you today?
                </div>
            </div>
            <div class="mn-ai-chips-grid">
                <button type="button" class="mn-ai-chip" onclick="window.location.href='/features'">
                    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#38BDF8" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
                        <polyline points="22 12 18 12 15 21 9 3 6 12 2 12"></polyline>
                    </svg>
                    <span>Run Disease Prediction</span>
                </button>
                <button type="button" class="mn-ai-chip" onclick="window.location.href='/scan-report'">
                    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#A78BFA" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
                        <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"></path>
                        <polyline points="14 2 14 8 20 8"></polyline>
                        <line x1="16" y1="13" x2="8" y2="13"></line>
                        <line x1="16" y1="17" x2="8" y2="17"></line>
                    </svg>
                    <span>Scan Medical Report</span>
                </button>
                <button type="button" class="mn-ai-chip" onclick="window.location.href='/contact'">
                    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#E2E8F0" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
                        <path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z"></path>
                        <circle cx="12" cy="10" r="3"></circle>
                    </svg>
                    <span>Find Hospitals</span>
                </button>
                <button type="button" class="mn-ai-chip" onclick="window.__mnFocusQuestion()">
                    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#818CF8" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
                        <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"></path>
                    </svg>
                    <span>Ask a Question</span>
                </button>
            </div>
        `;
        dom.messagesWrap.appendChild(welcome);
    }

    window.__mnFocusQuestion = function () {
        if (dom.textarea) {
            dom.textarea.focus();
            dom.textarea.placeholder = 'Ask any medical or lab report question...';
        }
    };

    window.__mnSendPrompt = function (text) {
        if (dom.textarea) {
            dom.textarea.value = text;
            dom.sendBtn.disabled = false;
            handleSendMessage();
        }
    };

    function formatTime(timestamp) {
        const d = new Date(timestamp || Date.now());
        return d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
    }

    function appendMessageToDOM(msg, shouldScroll = true) {
        // Remove welcome screen if present
        const welcome = dom.messagesWrap.querySelector('.mn-ai-welcome');
        if (welcome) welcome.remove();

        const msgWrapper = document.createElement('div');
        msgWrapper.className = `mn-ai-message mn-ai-message--${msg.role}`;
        msgWrapper.id = `mn-msg-${msg.id}`;

        if (msg.role === 'user') {
            msgWrapper.innerHTML = `
                <div class="mn-ai-bubble-user">${escapeHtml(msg.content)}</div>
                <div class="mn-ai-msg-footer">
                    <span class="mn-ai-time">${formatTime(msg.timestamp)}</span>
                </div>
            `;
        } else {
            let actionsHtml = '';
            if (msg.actions && Array.isArray(msg.actions) && msg.actions.length > 0) {
                actionsHtml = '<div class="mn-ai-actions-row">' +
                    msg.actions.map(act => `<a href="${escapeHtml(act.url)}" class="mn-ai-route-btn">${escapeHtml(act.label || act.title || 'Open')}</a>`).join('') +
                    '</div>';
            }

            msgWrapper.innerHTML = `
                <div class="mn-ai-bubble-assistant">
                    <div class="mn-ai-bubble-content">${renderMarkdown(msg.content)}</div>
                    ${actionsHtml}
                </div>
                <div class="mn-ai-msg-footer">
                    <button type="button" class="mn-ai-action-btn" onclick="window.__mnCopyMessage(this, '${msg.id}')" title="Copy message text">
                        <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="9" y="9" width="13" height="13" rx="2" ry="2"></rect><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"></path></svg>
                        <span>Copy</span>
                    </button>
                    <button type="button" class="mn-ai-action-btn" onclick="window.__mnRetryLast()" title="Regenerate this response">
                        <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="23 4 23 10 17 10"></polyline><path d="M20.49 15a9 9 0 1 1-2.12-9.36L23 10"></path></svg>
                        <span>Retry</span>
                    </button>
                    <span class="mn-ai-time">${formatTime(msg.timestamp)}</span>
                </div>
            `;
        }

        dom.messagesWrap.appendChild(msgWrapper);
        if (shouldScroll) scrollToBottom();
    }

    /* ==========================================================================
       7. REAL-TIME AI STREAMING PIPELINE (SSE / CHUNKS)
       ========================================================================== */

    async function handleSendMessage() {
        const text = dom.textarea.value.trim();
        if (!text || isGenerating) return;

        dom.textarea.value = '';
        dom.textarea.style.height = 'auto';
        dom.sendBtn.disabled = true;

        await sendUserMessage(text);
    }

    async function sendUserMessage(text) {
        const session = getActiveSession();

        // 1. If first message, update session title
        if (session.messages.length === 0) {
            session.title = generateTitleFromMessage(text);
            saveSessions();
            renderSidebar();
        }

        // 2. Add user message
        const userMsg = {
            id: 'msg_u_' + Date.now(),
            role: 'user',
            content: text,
            timestamp: Date.now()
        };
        session.messages.push(userMsg);
        session.updatedAt = Date.now();
        saveSessions();
        appendMessageToDOM(userMsg, true);

        // 3. Create placeholder assistant message
        const asstId = 'msg_a_' + Date.now();
        const asstMsg = {
            id: asstId,
            role: 'assistant',
            content: '',
            timestamp: Date.now(),
            actions: []
        };
        session.messages.push(asstMsg);

        // Render assistant bubble with typing indicator
        const asstWrapper = document.createElement('div');
        asstWrapper.className = 'mn-ai-message mn-ai-message--assistant';
        asstWrapper.id = `mn-msg-${asstId}`;
        asstWrapper.innerHTML = `
            <div class="mn-ai-bubble-assistant">
                <div class="mn-ai-typing" id="mn-typing-${asstId}">
                    <span class="mn-ai-typing-dot"></span>
                    <span class="mn-ai-typing-dot"></span>
                    <span class="mn-ai-typing-dot"></span>
                </div>
                <div class="mn-ai-bubble-content" id="mn-content-${asstId}" style="display: none;"></div>
            </div>
            <div class="mn-ai-msg-footer" style="display: none;" id="mn-footer-${asstId}">
                <button type="button" class="mn-ai-action-btn" onclick="window.__mnCopyMessage(this, '${asstId}')">
                    <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="9" y="9" width="13" height="13" rx="2" ry="2"></rect><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"></path></svg>
                    <span>Copy</span>
                </button>
                <button type="button" class="mn-ai-action-btn" onclick="window.__mnRetryLast()">
                    <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="23 4 23 10 17 10"></polyline><path d="M20.49 15a9 9 0 1 1-2.12-9.36L23 10"></path></svg>
                    <span>Retry</span>
                </button>
                <span class="mn-ai-time">${formatTime(Date.now())}</span>
            </div>
        `;
        dom.messagesWrap.appendChild(asstWrapper);
        scrollToBottom();

        // 4. Setup streaming state
        isGenerating = true;
        dom.stopContainer.style.display = 'block';
        activeAbortController = new AbortController();

        let accumulatedText = '';
        let hasReceivedFirstChunk = false;
        let finalActions = [];

        // Build history for API
        const historyForAPI = session.messages.slice(0, -2).map(m => ({
            role: m.role,
            content: m.content
        }));

        const csrfToken = (document.querySelector('meta[name="csrf-token"]') || {}).content || '';
        const payloadBody = JSON.stringify({
            message: text,
            conversation_id: session.id,
            history: historyForAPI,
            current_page: window.location.pathname,
            page_context: {
                pathname: window.location.pathname,
                title: document.title
            }
        });

        async function runStreamRequest() {
            const response = await fetch('/api/chat/stream', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': csrfToken },
                body: payloadBody,
                signal: activeAbortController.signal
            });

            if (!response.ok) {
                let errDetail = `HTTP error ${response.status}`;
                try {
                    const errJson = await response.json();
                    if (errJson && errJson.error) errDetail = errJson.error;
                } catch (e) {}
                throw new Error(errDetail);
            }

            if (!response.body || !response.body.getReader) {
                throw new Error('Streaming body unavailable');
            }

            const reader = response.body.getReader();
            const decoder = new TextDecoder('utf-8');
            let buffer = '';

            const typingEl = document.getElementById(`mn-typing-${asstId}`);
            const contentEl = document.getElementById(`mn-content-${asstId}`);

            while (true) {
                const { done, value } = await reader.read();
                if (done) break;

                buffer += decoder.decode(value, { stream: true });
                const lines = buffer.split('\n');
                buffer = lines.pop(); // keep remainder

                for (const line of lines) {
                    const trimmed = line.trim();
                    if (!trimmed || !trimmed.startsWith('data:')) continue;

                    const dataStr = trimmed.slice(5).trim();
                    if (!dataStr) continue;

                    try {
                        const event = JSON.parse(dataStr);
                        if (event.type === 'chunk') {
                            if (!hasReceivedFirstChunk) {
                                hasReceivedFirstChunk = true;
                                if (typingEl) typingEl.style.display = 'none';
                                if (contentEl) contentEl.style.display = 'block';
                            }
                            accumulatedText += event.text;
                            if (contentEl) {
                                contentEl.innerHTML = renderMarkdown(accumulatedText) + '<span class="mn-ai-cursor"></span>';
                            }
                            scrollToBottom();
                        } else if (event.type === 'done') {
                            if (event.actions) finalActions = event.actions;
                            if (event.reply && !accumulatedText) {
                                accumulatedText = event.reply;
                            }
                        } else if (event.type === 'error') {
                            if (!hasReceivedFirstChunk) {
                                hasReceivedFirstChunk = true;
                                if (typingEl) typingEl.style.display = 'none';
                                if (contentEl) contentEl.style.display = 'block';
                            }
                            if (event.reply && !accumulatedText) {
                                accumulatedText = event.reply;
                            } else if (!accumulatedText.includes(event.error)) {
                                accumulatedText += `\n\n*Notice: ${escapeHtml(event.error || 'Streaming error')}*`;
                            }
                            if (contentEl) {
                                contentEl.innerHTML = renderMarkdown(accumulatedText);
                            }
                        }
                    } catch (parseErr) {
                        // ignore keepalive or parse hiccups
                    }
                }
            }
        }

        try {
            try {
                await runStreamRequest();
            } catch (firstErr) {
                if (firstErr.name === 'AbortError' || hasReceivedFirstChunk) throw firstErr;
                // Transient Render/HTTP2 stream retry after brief backoff
                await new Promise(r => setTimeout(r, 700));
                try {
                    await runStreamRequest();
                } catch (secondErr) {
                    if (secondErr.name === 'AbortError' || hasReceivedFirstChunk) throw secondErr;
                    // Fallback to non-streaming /api/chat JSON endpoint
                    const fbRes = await fetch('/api/chat', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': csrfToken },
                        body: payloadBody,
                        signal: activeAbortController.signal
                    });
                    if (!fbRes.ok) throw secondErr;
                    const fbData = await fbRes.json();
                    if (fbData && fbData.reply) {
                        accumulatedText = fbData.reply;
                        if (fbData.actions) finalActions = fbData.actions;
                    } else {
                        throw secondErr;
                    }
                }
            }
        } catch (err) {
            if (err.name === 'AbortError') {
                accumulatedText += ' *(Response generation stopped by user)*';
            } else {
                accumulatedText += `\n\n⚠️ **Connection Notice:** Unable to reach AI streaming endpoint. (${err.message}).`;
            }
        } finally {
            isGenerating = false;
            dom.stopContainer.style.display = 'none';
            activeAbortController = null;
            dom.sendBtn.disabled = !dom.textarea.value.trim();

            // Finalize bubble in DOM and session
            const typingEl = document.getElementById(`mn-typing-${asstId}`);
            const contentEl = document.getElementById(`mn-content-${asstId}`);
            const footerEl = document.getElementById(`mn-footer-${asstId}`);

            if (typingEl) typingEl.style.display = 'none';
            if (contentEl) {
                contentEl.style.display = 'block';
                contentEl.innerHTML = renderMarkdown(accumulatedText || 'Consultation complete.');
            }
            if (footerEl) footerEl.style.display = 'flex';

            asstMsg.content = accumulatedText || 'Consultation complete.';
            asstMsg.actions = finalActions;
            saveSessions();
            scrollToBottom();
        }
    }

    /* ==========================================================================
       8. INITIALIZATION
       ========================================================================== */

    function init() {
        injectStyles();
        createDOM();
        loadSessions();
        renderSidebar();
        renderActiveMessages();
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }

})();
