/**
 * AI女友 - 聊天客户端
 * WebSocket 实时通信 + 记忆管理 + 角色选择
 * 原生 JS，无框架依赖
 */
(function () {
    'use strict';

    // ==================== 状态管理 ====================
    const state = {
        ws: null,
        connected: false,
        currentCharacter: '爱莉希雅',
        characters: {},
        userNickname: localStorage.getItem('aigf_nickname') || '',
        serverHost: localStorage.getItem('aigf_host') || window.location.hostname,
        serverPort: localStorage.getItem('aigf_port') || '8080',
        reconnectTimer: null,
        reconnectAttempts: 0,
        maxReconnectAttempts: 5,
    };

    // ==================== DOM 引用 ====================
    const $ = (sel) => document.querySelector(sel);
    const $$ = (sel) => document.querySelectorAll(sel);

    const dom = {
        messages: $('#chat-messages'),
        input: $('#message-input'),
        sendBtn: $('#btn-send'),
        typing: $('#typing-indicator'),
        statusDot: $('#status-dot'),
        titleText: $('#title-text'),
        // 侧边栏
        sidebar: $('#sidebar'),
        memoryPanel: $('#memory-panel'),
        overlay: $('#overlay'),
        // 设置
        charSelect: $('#character-select'),
        charPreview: $('#character-preview'),
        serverHost: $('#server-host'),
        serverPort: $('#server-port'),
        userNickname: $('#user-nickname'),
        // 记忆
        memoryContent: $('#memory-content'),
        memoryKey: $('#memory-key'),
        memoryValue: $('#memory-value'),
        memorySaveBtn: $('#btn-memory-save'),
    };

    // ==================== 连接管理 ====================

    function getWsUrl() {
        const host = state.serverHost || window.location.hostname;
        const port = state.serverPort || '8080';
        return `ws://${host}:${port}/ws/chat?character=${encodeURIComponent(state.currentCharacter)}`;
    }

    function connect() {
        if (state.ws) {
            state.ws.close();
            state.ws = null;
        }

        setStatus('connecting');
        console.log('[WS] 正在连接...', getWsUrl());

        try {
            state.ws = new WebSocket(getWsUrl());
        } catch (e) {
            console.error('[WS] 创建连接失败:', e);
            setStatus('disconnected');
            scheduleReconnect();
            return;
        }

        state.ws.onopen = () => {
            console.log('[WS] 已连接');
            state.connected = true;
            state.reconnectAttempts = 0;
            setStatus('connected');
            clearReconnectTimer();
        };

        state.ws.onmessage = (event) => {
            try {
                const data = JSON.parse(event.data);
                handleMessage(data);
            } catch (e) {
                console.error('[WS] 消息解析失败:', e);
            }
        };

        state.ws.onclose = (event) => {
            console.log('[WS] 断开连接:', event.code, event.reason);
            state.connected = false;
            setStatus('disconnected');
            state.ws = null;
            if (event.code !== 1000) {
                scheduleReconnect();
            }
        };

        state.ws.onerror = (error) => {
            console.error('[WS] 连接错误:', error);
            setStatus('disconnected');
        };
    }

    function scheduleReconnect() {
        if (state.reconnectAttempts >= state.maxReconnectAttempts) {
            console.log('[WS] 重连次数已达上限');
            addSystemMsg('❌ 连接失败，请检查服务器是否启动，然后点击"重新连接"');
            return;
        }
        const delay = Math.min(1000 * Math.pow(2, state.reconnectAttempts), 10000);
        state.reconnectAttempts++;
        console.log(`[WS] ${delay/1000}秒后第${state.reconnectAttempts}次重连...`);
        state.reconnectTimer = setTimeout(connect, delay);
    }

    function clearReconnectTimer() {
        if (state.reconnectTimer) {
            clearTimeout(state.reconnectTimer);
            state.reconnectTimer = null;
        }
    }

    function setStatus(status) {
        ['connected', 'connecting', 'disconnected'].forEach(s => dom.statusDot.classList.remove(s));
        dom.statusDot.classList.add(status);
        dom.statusDot.title = status === 'connected' ? '已连接' :
                              status === 'connecting' ? '连接中...' : '未连接';
    }

    function send(msg) {
        if (!state.ws || state.ws.readyState !== WebSocket.OPEN) {
            addSystemMsg('⚠️ 未连接到服务器，请检查连接');
            return false;
        }
        state.ws.send(JSON.stringify({ type: msg.type, content: msg.content, ...msg }));
        return true;
    }

    // ==================== 消息处理 ====================

    function handleMessage(data) {
        switch (data.type) {
            case 'connected':
                onConnected(data);
                break;
            case 'thinking':
                showTyping(true);
                break;
            case 'reply':
                showTyping(false);
                addAIMsg(data.content);
                break;
            case 'memory_updated':
                refreshMemoryPanel(data.facts);
                break;
            case 'memory_auto_extracted':
                onMemoryAutoExtracted(data.facts);
                break;
            case 'memory_data':
                refreshMemoryPanel(data.facts);
                break;
            case 'error':
                addSystemMsg('⚠️ ' + data.content);
                break;
            case 'pong':
                break;
            default:
                console.log('[WS] 未知消息类型:', data.type);
        }
    }

    function onConnected(data) {
        const char = data.character || {};
        const memory = data.memory || [];

        dom.titleText.textContent = char.name || state.currentCharacter;
        document.title = `✨ ${char.name || 'AI女友'} - 聊天`;

        // 如果有已保存的昵称，自动发送给AI
        if (state.userNickname && memory.length === 0) {
            send({ type: 'memory_save', key: '名字', value: state.userNickname, category: 'basic' });
        }

        if (memory.length > 0) {
            refreshMemoryPanel(memory);
        }

        // 状态恢复后重新请求记忆
        requestMemory();

        addSystemMsg(`💕 ${char.name || '她'} 已上线~`);
    }

    function onMemoryAutoExtracted(facts) {
        if (!facts || facts.length === 0) return;
        const items = facts.map(f => f.value || f.item).filter(Boolean).slice(0, 3);
        const toast = document.createElement('div');
        toast.className = 'memory-toast';
        toast.textContent = `🧠 我记住了: ${items.join('、')}`;
        document.body.appendChild(toast);
        setTimeout(() => toast.remove(), 3100);

        // 刷新记忆面板
        requestMemory();
    }

    function requestMemory() {
        send({ type: 'memory_get' });
    }

    // ==================== UI 渲染 ====================

    function addMessage(role, content, characterName) {
        const div = document.createElement('div');
        div.className = `message ${role}`;

        if (role === 'assistant' && characterName) {
            const roleLabel = document.createElement('div');
            roleLabel.className = 'msg-role';
            roleLabel.textContent = characterName;
            div.appendChild(roleLabel);
        }

        const text = document.createElement('div');
        text.textContent = content;
        div.appendChild(text);

        dom.messages.appendChild(div);
        scrollToBottom();
    }

    function addAIMsg(content) {
        addMessage('assistant', content, state.currentCharacter);
        // 存入记忆存储
        if (state.userNickname) {
            state._msgCount = (state._msgCount || 0) + 1;
        }
    }

    function addUserMsg(content) {
        addMessage('user', content);
    }

    function addSystemMsg(content) {
        const div = document.createElement('div');
        div.className = 'message system-msg';
        const p = document.createElement('p');
        p.style.cssText = 'font-size:12px;color:var(--text-hint);text-align:center;padding:6px 0;';
        p.textContent = content;
        div.appendChild(p);
        dom.messages.appendChild(div);
        scrollToBottom();
    }

    function showTyping(show) {
        dom.typing.classList.toggle('hidden', !show);
        if (show) scrollToBottom();
    }

    function scrollToBottom() {
        requestAnimationFrame(() => {
            const container = $('#chat-container');
            container.scrollTop = container.scrollHeight;
        });
    }

    function refreshMemoryPanel(facts) {
        if (!facts || facts.length === 0) {
            dom.memoryContent.innerHTML = '<p class="hint-text">还没有记住什么...<br>多聊聊天，我会记住关于你的事~</p>';
            return;
        }
        dom.memoryContent.innerHTML = facts.map(f => `
            <div class="memory-item">
                <div>
                    <span class="mem-key">${escHtml(f.key)}</span>
                    <span class="mem-value">: ${escHtml(f.value)}</span>
                </div>
                <button class="mem-delete" data-key="${escHtml(f.key)}" title="删除">✕</button>
            </div>
        `).join('');

        // 删除按钮事件
        dom.memoryContent.querySelectorAll('.mem-delete').forEach(btn => {
            btn.addEventListener('click', () => {
                const key = btn.dataset.key;
                if (key) send({ type: 'memory_delete', key });
            });
        });
    }

    function escHtml(str) {
        const div = document.createElement('div');
        div.textContent = String(str);
        return div.innerHTML;
    }

    // ==================== 角色选择 ====================

    async function loadCharacters() {
        try {
            const host = state.serverHost || window.location.hostname;
            const port = state.serverPort || '8080';
            const resp = await fetch(`http://${host}:${port}/api/characters`);
            const data = await resp.json();
            state.characters = data.characters || {};

            dom.charSelect.innerHTML = Object.keys(state.characters).map(name =>
                `<option value="${name}" ${name === state.currentCharacter ? 'selected' : ''}>${name}</option>`
            ).join('');

            updateCharacterPreview();
        } catch (e) {
            console.error('加载角色失败:', e);
            dom.charSelect.innerHTML = '<option>加载失败，使用默认</option>';
        }
    }

    function updateCharacterPreview() {
        const name = dom.charSelect.value;
        const char = state.characters[name];
        if (!char) {
            dom.charPreview.classList.remove('show');
            return;
        }
        dom.charPreview.innerHTML = `
            <div class="char-name">${char.name}</div>
            <div class="char-detail">${char.identity} | ${char.origin || ''} | ${char.age || ''}</div>
            <div class="char-traits">
                ${(char.traits || []).slice(0, 4).map(t => `<span class="char-trait">${t}</span>`).join('')}
            </div>
        `;
        dom.charPreview.classList.add('show');
    }

    function switchCharacter() {
        const newChar = dom.charSelect.value;
        if (newChar === state.currentCharacter) return;
        state.currentCharacter = newChar;
        addSystemMsg(`🔄 已切换到 ${newChar}`);
        // 重新连接以切换角色
        connect();
        closeSidebar();
    }

    // ==================== 侧边栏控制 ====================

    function openSidebar() {
        dom.sidebar.classList.remove('hidden');
        dom.overlay.classList.remove('hidden');
    }

    function closeSidebar() {
        dom.sidebar.classList.add('hidden');
        dom.memoryPanel.classList.add('hidden');
        dom.overlay.classList.add('hidden');
    }

    function toggleMemoryPanel() {
        const isOpen = !dom.memoryPanel.classList.contains('hidden');
        if (isOpen) {
            dom.memoryPanel.classList.add('hidden');
            dom.overlay.classList.add('hidden');
        } else {
            dom.memoryPanel.classList.remove('hidden');
            dom.overlay.classList.remove('hidden');
            requestMemory();
        }
    }

    // ==================== 事件处理 ====================

    function handleSend() {
        const text = dom.input.value.trim();
        if (!text) return;
        if (!state.connected) {
            addSystemMsg('⚠️ 未连接到服务器');
            return;
        }

        addUserMsg(text);
        send({ type: 'chat', content: text });
        dom.input.value = '';
        dom.input.focus();
    }

    function handleSaveMemory() {
        const key = dom.memoryKey.value.trim();
        const value = dom.memoryValue.value.trim();
        if (!key || !value) return;

        send({ type: 'memory_save', key, value, category: 'general' });
        dom.memoryKey.value = '';
        dom.memoryValue.value = '';
    }

    function handleSaveNickname() {
        const name = dom.userNickname.value.trim();
        state.userNickname = name;
        localStorage.setItem('aigf_nickname', name);
        if (name && state.connected) {
            send({ type: 'memory_save', key: '名字', value: name, category: 'basic' });
        }
        addSystemMsg(name ? `✅ 昵称已保存: ${name}` : '✅ 昵称已清空');
    }

    // ==================== 事件绑定 ====================

    // 发送按钮
    dom.sendBtn.addEventListener('click', handleSend);

    // 回车发送
    dom.input.addEventListener('keydown', (e) => {
        if (e.key === 'Enter' && !e.shiftKey) {
            e.preventDefault();
            handleSend();
        }
    });

    // 侧边栏
    $('#btn-menu').addEventListener('click', openSidebar);
    $('#btn-sidebar-close').addEventListener('click', closeSidebar);
    dom.overlay.addEventListener('click', closeSidebar);

    // 记忆面板
    $('#btn-memory').addEventListener('click', toggleMemoryPanel);
    $('#btn-memory-close').addEventListener('click', () => {
        dom.memoryPanel.classList.add('hidden');
        dom.overlay.classList.add('hidden');
    });

    // 角色选择
    dom.charSelect.addEventListener('change', () => {
        updateCharacterPreview();
        switchCharacter();
    });

    // 记忆保存
    dom.memorySaveBtn.addEventListener('click', handleSaveMemory);
    dom.memoryKey.addEventListener('keydown', (e) => {
        if (e.key === 'Enter') dom.memoryValue.focus();
    });
    dom.memoryValue.addEventListener('keydown', (e) => {
        if (e.key === 'Enter') handleSaveMemory();
    });

    // 重新连接
    $('#btn-reconnect').addEventListener('click', () => {
        const host = dom.serverHost.value.trim();
        const port = dom.serverPort.value.trim();
        if (host) {
            state.serverHost = host;
            localStorage.setItem('aigf_host', host);
        }
        if (port) {
            state.serverPort = port;
            localStorage.setItem('aigf_port', port);
        }
        state.reconnectAttempts = 0;
        clearReconnectTimer();
        connect();
        closeSidebar();
    });

    // 保存昵称
    $('#btn-save-nickname').addEventListener('click', handleSaveNickname);

    // 页面关闭时清理
    window.addEventListener('beforeunload', () => {
        if (state.ws) {
            state.ws.close(1000, '页面关闭');
        }
    });

    // 键盘快捷键: Ctrl+K 切换记忆面板
    window.addEventListener('keydown', (e) => {
        if ((e.ctrlKey || e.metaKey) && e.key === 'k') {
            e.preventDefault();
            toggleMemoryPanel();
        }
    });

    // ==================== 初始化 ====================

    function init() {
        // 恢复设置
        dom.serverHost.value = state.serverHost;
        dom.serverPort.value = state.serverPort;
        dom.userNickname.value = state.userNickname;

        // 加载角色列表
        loadCharacters().then(() => {
            // 连接 WebSocket
            connect();
        }).catch(() => {
            // 即使角色加载失败也尝试连接
            connect();
        });

        console.log('✨ AI女友聊天客户端已就绪');
    }

    init();
})();
