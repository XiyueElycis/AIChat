package com.aigf.app;

import android.os.Bundle;
import android.text.TextUtils;
import android.view.View;
import android.view.inputmethod.EditorInfo;
import android.widget.EditText;
import android.widget.ImageButton;
import android.widget.TextView;
import android.widget.Toast;

import androidx.appcompat.app.AlertDialog;
import androidx.appcompat.app.AppCompatActivity;
import androidx.recyclerview.widget.LinearLayoutManager;
import androidx.recyclerview.widget.RecyclerView;

/**
 * 聊天界面 - WebSocket 实时聊天 + 记忆管理
 */
public class ChatActivity extends AppCompatActivity {

    private RecyclerView rvChat;
    private EditText etMessage;
    private ImageButton btnSend;
    private TextView tvCharName, tvTyping;
    private View dotStatus;

    private ChatAdapter chatAdapter;
    private WebSocketClient wsClient;

    private String serverHost;
    private int serverPort;
    private String character;
    private String nickname;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_chat);

        // 获取 Intent 参数
        serverHost = getIntent().getStringExtra("server_host");
        serverPort = getIntent().getIntExtra("server_port", 8080);
        character = getIntent().getStringExtra("character");
        nickname = getIntent().getStringExtra("nickname");

        if (serverHost == null) serverHost = "192.168.1.1";
        if (character == null) character = "爱莉希雅";

        initViews();
        initWebSocket();
    }

    private void initViews() {
        rvChat = findViewById(R.id.rv_chat);
        etMessage = findViewById(R.id.et_message);
        btnSend = findViewById(R.id.btn_send);
        tvCharName = findViewById(R.id.tv_char_name);
        tvTyping = findViewById(R.id.tv_typing);
        dotStatus = findViewById(R.id.dot_status);

        tvCharName.setText("✨ " + character);

        // RecyclerView 设置
        chatAdapter = new ChatAdapter();
        chatAdapter.setCharacterName(character);
        rvChat.setAdapter(chatAdapter);
        rvChat.setLayoutManager(new LinearLayoutManager(this));
        rvChat.addOnLayoutChangeListener((v, left, top, right, bottom, oldLeft, oldTop, oldRight, oldBottom) -> {
            if (bottom < oldBottom && chatAdapter.getItemCount() > 0) {
                rvChat.postDelayed(() -> rvChat.smoothScrollToPosition(chatAdapter.getItemCount() - 1), 100);
            }
        });

        // 发送按钮
        btnSend.setOnClickListener(v -> sendMessage());

        // 键盘发送
        etMessage.setOnEditorActionListener((v, actionId, event) -> {
            if (actionId == EditorInfo.IME_ACTION_SEND) {
                sendMessage();
                return true;
            }
            return false;
        });

        // 记忆按钮
        findViewById(R.id.btn_memory).setOnClickListener(v -> showMemoryDialog());
    }

    private void initWebSocket() {
        wsClient = new WebSocketClient();
        wsClient.setOnMessageListener(new WebSocketClient.OnMessageListener() {
            @Override
            public void onConnected(String characterName) {
                runOnUiThread(() -> {
                    dotStatus.setBackgroundResource(R.drawable.status_dot_green);
                    chatAdapter.addMessage(ChatMessage.system("💕 " + characterName + " 已上线~"));

                    // 发送昵称作为记忆
                    if (!TextUtils.isEmpty(nickname)) {
                        wsClient.sendMemorySave("名字", nickname);
                    }

                    // 请求已有记忆
                    wsClient.requestMemory();
                });
            }

            @Override
            public void onReply(String content) {
                runOnUiThread(() -> {
                    tvTyping.setVisibility(View.GONE);
                    chatAdapter.addMessage(ChatMessage.ai(content, character));
                    scrollToBottom();
                });
            }

            @Override
            public void onThinking() {
                runOnUiThread(() -> tvTyping.setVisibility(View.VISIBLE));
            }

            @Override
            public void onMemoryUpdated() {
                // 记忆更新，静默处理
            }

            @Override
            public void onError(String error) {
                runOnUiThread(() -> {
                    tvTyping.setVisibility(View.GONE);
                    chatAdapter.addMessage(ChatMessage.system("⚠ " + error));
                });
            }

            @Override
            public void onDisconnected() {
                runOnUiThread(() -> {
                    dotStatus.setBackgroundResource(R.drawable.status_dot_red);
                    tvTyping.setVisibility(View.GONE);
                });
            }

            @Override
            public void onStatusChanged(boolean connected) {
                runOnUiThread(() -> {
                    dotStatus.setBackgroundResource(connected ?
                            R.drawable.status_dot_green : R.drawable.status_dot_red);
                });
            }
        });

        // 连接服务器
        chatAdapter.addMessage(ChatMessage.system("🔗 正在连接 " + serverHost + ":" + serverPort + "..."));
        wsClient.connect(serverHost, serverPort, character);
    }

    private void sendMessage() {
        String text = etMessage.getText().toString().trim();
        if (TextUtils.isEmpty(text)) return;
        if (!wsClient.isConnected()) {
            Toast.makeText(this, "未连接到服务器", Toast.LENGTH_SHORT).show();
            return;
        }

        chatAdapter.addMessage(ChatMessage.user(text));
        wsClient.sendChat(text);
        etMessage.setText("");
        scrollToBottom();
    }

    private void showMemoryDialog() {
        if (!wsClient.isConnected()) {
            Toast.makeText(this, "未连接到服务器", Toast.LENGTH_SHORT).show();
            return;
        }

        AlertDialog.Builder builder = new AlertDialog.Builder(this);
        builder.setTitle("🧠 手动添加记忆");

        // 自定义布局
        final EditText inputKey = new EditText(this);
        inputKey.setHint("标签（如：名字）");
        inputKey.setTextColor(0xFFF0E6FF);
        inputKey.setHintTextColor(0xFF7B6F99);
        inputKey.setPadding(32, 24, 32, 8);

        final EditText inputValue = new EditText(this);
        inputValue.setHint("内容（如：小明）");
        inputValue.setTextColor(0xFFF0E6FF);
        inputValue.setHintTextColor(0xFF7B6F99);
        inputValue.setPadding(32, 8, 32, 24);

        android.widget.LinearLayout layout = new android.widget.LinearLayout(this);
        layout.setOrientation(android.widget.LinearLayout.VERTICAL);
        layout.addView(inputKey);
        layout.addView(inputValue);
        builder.setView(layout);

        builder.setPositiveButton("记住", (dialog, which) -> {
            String key = inputKey.getText().toString().trim();
            String value = inputValue.getText().toString().trim();
            if (!TextUtils.isEmpty(key) && !TextUtils.isEmpty(value)) {
                wsClient.sendMemorySave(key, value);
                chatAdapter.addMessage(ChatMessage.system("🧠 已记住: " + key + " = " + value));
            }
        });
        builder.setNegativeButton("取消", null);
        builder.show();
    }

    private void scrollToBottom() {
        rvChat.post(() -> {
            if (chatAdapter.getItemCount() > 0) {
                rvChat.smoothScrollToPosition(chatAdapter.getItemCount() - 1);
            }
        });
    }

    @Override
    protected void onDestroy() {
        super.onDestroy();
        if (wsClient != null) {
            wsClient.disconnect();
        }
    }
}
