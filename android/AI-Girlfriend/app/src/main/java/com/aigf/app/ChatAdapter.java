package com.aigf.app;

import android.view.LayoutInflater;
import android.view.View;
import android.view.ViewGroup;
import android.widget.TextView;

import androidx.annotation.NonNull;
import androidx.recyclerview.widget.RecyclerView;

import java.util.ArrayList;
import java.util.List;

/**
 * 聊天消息 RecyclerView 适配器
 * 支持三种消息类型：用户、AI、系统
 */
public class ChatAdapter extends RecyclerView.Adapter<ChatAdapter.ViewHolder> {

    private final List<ChatMessage> messages = new ArrayList<>();
    private String characterName = "她";

    public void setCharacterName(String name) {
        this.characterName = name;
    }

    public void addMessage(ChatMessage msg) {
        messages.add(msg);
        notifyItemInserted(messages.size() - 1);
    }

    public void clear() {
        messages.clear();
        notifyDataSetChanged();
    }

    @NonNull
    @Override
    public ViewHolder onCreateViewHolder(@NonNull ViewGroup parent, int viewType) {
        View view = LayoutInflater.from(parent.getContext())
                .inflate(R.layout.item_chat_message, parent, false);
        return new ViewHolder(view);
    }

    @Override
    public void onBindViewHolder(@NonNull ViewHolder holder, int position) {
        ChatMessage msg = messages.get(position);
        holder.bind(msg, characterName);
    }

    @Override
    public int getItemCount() {
        return messages.size();
    }

    static class ViewHolder extends RecyclerView.ViewHolder {
        View layoutAi, layoutUser;
        TextView tvAiName, tvAiContent, tvUserContent, tvSystem;

        ViewHolder(View itemView) {
            super(itemView);
            layoutAi = itemView.findViewById(R.id.layout_ai);
            layoutUser = itemView.findViewById(R.id.layout_user);
            tvAiName = itemView.findViewById(R.id.tv_ai_name);
            tvAiContent = itemView.findViewById(R.id.tv_ai_content);
            tvUserContent = itemView.findViewById(R.id.tv_user_content);
            tvSystem = itemView.findViewById(R.id.tv_system);
        }

        void bind(ChatMessage msg, String charName) {
            // 隐藏所有
            layoutAi.setVisibility(View.GONE);
            layoutUser.setVisibility(View.GONE);
            tvSystem.setVisibility(View.GONE);

            switch (msg.getType()) {
                case ChatMessage.TYPE_AI:
                    layoutAi.setVisibility(View.VISIBLE);
                    tvAiName.setText(msg.getCharacterName() != null ? msg.getCharacterName() : charName);
                    tvAiContent.setText(msg.getContent());
                    break;
                case ChatMessage.TYPE_USER:
                    layoutUser.setVisibility(View.VISIBLE);
                    tvUserContent.setText(msg.getContent());
                    break;
                case ChatMessage.TYPE_SYSTEM:
                    tvSystem.setVisibility(View.VISIBLE);
                    tvSystem.setText(msg.getContent());
                    break;
            }
        }
    }
}
