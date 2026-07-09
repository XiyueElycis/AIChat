package com.aigf.app;

import android.os.Handler;
import android.os.Looper;
import android.util.Log;

import com.google.gson.Gson;
import com.google.gson.JsonObject;

import java.util.concurrent.TimeUnit;

import okhttp3.OkHttpClient;
import okhttp3.Request;
import okhttp3.Response;
import okhttp3.WebSocket;
import okhttp3.WebSocketListener;

/**
 * WebSocket 客户端 - 管理与 AI 女友服务器的实时连接
 * 支持自动重连、消息收发、状态回调
 */
public class WebSocketClient {
    private static final String TAG = "WSClient";
    private static final int MAX_RECONNECT_ATTEMPTS = 5;
    private static final long RECONNECT_BASE_DELAY_MS = 2000;

    private final OkHttpClient httpClient;
    private final Gson gson;
    private final Handler mainHandler;
    private WebSocket webSocket;
    private String serverUrl;
    private String character;
    private int reconnectAttempts = 0;
    private boolean isConnected = false;

    private OnMessageListener listener;

    public interface OnMessageListener {
        void onConnected(String characterName);
        void onReply(String content);
        void onThinking();
        void onMemoryUpdated();
        void onError(String error);
        void onDisconnected();
        void onStatusChanged(boolean connected);
    }

    public WebSocketClient() {
        this.httpClient = new OkHttpClient.Builder()
                .pingInterval(30, TimeUnit.SECONDS)
                .readTimeout(0, TimeUnit.MILLISECONDS)
                .build();
        this.gson = new Gson();
        this.mainHandler = new Handler(Looper.getMainLooper());
    }

    public void setOnMessageListener(OnMessageListener listener) {
        this.listener = listener;
    }

    /**
     * 连接到服务器
     * @param host 服务器 IP
     * @param port 端口
     * @param character 角色名
     */
    public void connect(String host, int port, String character) {
        this.character = character;
        this.serverUrl = "ws://" + host + ":" + port + "/ws/chat?character=" + character;
        this.reconnectAttempts = 0;
        doConnect();
    }

    private void doConnect() {
        if (webSocket != null) {
            webSocket.close(1000, "reconnect");
        }

        Request request = new Request.Builder()
                .url(serverUrl)
                .build();

        Log.d(TAG, "Connecting to: " + serverUrl);

        webSocket = httpClient.newWebSocket(request, new WebSocketListener() {
            @Override
            public void onOpen(WebSocket webSocket, Response response) {
                Log.d(TAG, "Connected");
                isConnected = true;
                reconnectAttempts = 0;
                mainHandler.post(() -> {
                    if (listener != null) {
                        listener.onStatusChanged(true);
                        listener.onConnected(character);
                    }
                });
            }

            @Override
            public void onMessage(WebSocket webSocket, String text) {
                handleMessage(text);
            }

            @Override
            public void onClosing(WebSocket webSocket, int code, String reason) {
                Log.d(TAG, "Closing: " + code + " " + reason);
                webSocket.close(1000, null);
            }

            @Override
            public void onClosed(WebSocket webSocket, int code, String reason) {
                Log.d(TAG, "Closed: " + code + " " + reason);
                isConnected = false;
                mainHandler.post(() -> {
                    if (listener != null) {
                        listener.onStatusChanged(false);
                        if (code != 1000) {
                            listener.onDisconnected();
                            scheduleReconnect();
                        }
                    }
                });
            }

            @Override
            public void onFailure(WebSocket webSocket, Throwable t, Response response) {
                Log.e(TAG, "Connection failed: " + t.getMessage());
                isConnected = false;
                mainHandler.post(() -> {
                    if (listener != null) {
                        listener.onStatusChanged(false);
                        listener.onError("连接失败: " + t.getMessage());
                        scheduleReconnect();
                    }
                });
            }
        });
    }

    private void scheduleReconnect() {
        if (reconnectAttempts >= MAX_RECONNECT_ATTEMPTS) {
            mainHandler.post(() -> {
                if (listener != null) {
                    listener.onError("重连次数已达上限，请检查服务器");
                }
            });
            return;
        }
        long delay = RECONNECT_BASE_DELAY_MS * (long) Math.pow(2, reconnectAttempts);
        reconnectAttempts++;
        Log.d(TAG, "Reconnecting in " + delay + "ms (attempt " + reconnectAttempts + ")");
        mainHandler.postDelayed(this::doConnect, delay);
    }

    private void handleMessage(String text) {
        try {
            JsonObject msg = gson.fromJson(text, JsonObject.class);
            String type = msg.has("type") ? msg.get("type").getAsString() : "";

            mainHandler.post(() -> {
                if (listener == null) return;

                switch (type) {
                    case "connected":
                        // Already handled in onOpen
                        break;
                    case "thinking":
                        listener.onThinking();
                        break;
                    case "reply":
                        String content = msg.get("content").getAsString();
                        listener.onReply(content);
                        break;
                    case "memory_updated":
                    case "memory_auto_extracted":
                        listener.onMemoryUpdated();
                        break;
                    case "error":
                        String err = msg.has("content") ? msg.get("content").getAsString() : "未知错误";
                        listener.onError(err);
                        break;
                }
            });
        } catch (Exception e) {
            Log.e(TAG, "Parse error: " + e.getMessage());
        }
    }

    /**
     * 发送聊天消息
     */
    public void sendChat(String content) {
        sendMessage("chat", "content", content);
    }

    /**
     * 保存记忆
     */
    public void sendMemorySave(String key, String value) {
        JsonObject msg = new JsonObject();
        msg.addProperty("type", "memory_save");
        msg.addProperty("key", key);
        msg.addProperty("value", value);
        msg.addProperty("category", "general");
        sendRaw(gson.toJson(msg));
    }

    /**
     * 请求记忆数据
     */
    public void requestMemory() {
        sendMessage("memory_get", null, null);
    }

    private void sendMessage(String type, String key, String value) {
        JsonObject msg = new JsonObject();
        msg.addProperty("type", type);
        if (key != null && value != null) {
            msg.addProperty(key, value);
        }
        sendRaw(gson.toJson(msg));
    }

    private void sendRaw(String json) {
        if (webSocket != null && isConnected) {
            webSocket.send(json);
        }
    }

    /**
     * 断开连接
     */
    public void disconnect() {
        if (webSocket != null) {
            webSocket.close(1000, "用户断开");
            webSocket = null;
        }
        isConnected = false;
    }

    public boolean isConnected() {
        return isConnected;
    }
}
