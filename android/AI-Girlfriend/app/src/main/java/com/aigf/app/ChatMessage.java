package com.aigf.app;

/**
 * 聊天消息数据模型
 */
public class ChatMessage {
    public static final int TYPE_USER = 0;
    public static final int TYPE_AI = 1;
    public static final int TYPE_SYSTEM = 2;

    private final int type;
    private final String content;
    private final String characterName;
    private final long timestamp;

    public ChatMessage(int type, String content, String characterName) {
        this.type = type;
        this.content = content;
        this.characterName = characterName;
        this.timestamp = System.currentTimeMillis();
    }

    public int getType() { return type; }
    public String getContent() { return content; }
    public String getCharacterName() { return characterName; }
    public long getTimestamp() { return timestamp; }

    public static ChatMessage user(String content) {
        return new ChatMessage(TYPE_USER, content, null);
    }

    public static ChatMessage ai(String content, String charName) {
        return new ChatMessage(TYPE_AI, content, charName);
    }

    public static ChatMessage system(String content) {
        return new ChatMessage(TYPE_SYSTEM, content, null);
    }
}
