package com.aigf.app;

import android.content.Intent;
import android.content.SharedPreferences;
import android.os.Bundle;
import android.text.TextUtils;
import android.view.View;
import android.widget.ArrayAdapter;
import android.widget.Button;
import android.widget.EditText;
import android.widget.ProgressBar;
import android.widget.Spinner;
import android.widget.TextView;
import android.widget.Toast;

import androidx.appcompat.app.AppCompatActivity;

import com.google.gson.Gson;
import com.google.gson.JsonObject;

import java.io.IOException;
import java.util.ArrayList;
import java.util.List;

import okhttp3.OkHttpClient;
import okhttp3.Request;
import okhttp3.Response;

/**
 * 主界面 - 连接设置、角色选择
 */
public class MainActivity extends AppCompatActivity {

    private static final String PREFS_NAME = "aigf_settings";
    private static final String KEY_HOST = "server_host";
    private static final String KEY_PORT = "server_port";
    private static final String KEY_CHARACTER = "character";
    private static final String KEY_NICKNAME = "nickname";

    private EditText etServerIp, etServerPort, etNickname;
    private Spinner spinnerCharacter;
    private Button btnConnect;
    private TextView tvStatus;
    private ProgressBar progressBar;

    private final List<String> characterNames = new ArrayList<>();
    private ArrayAdapter<String> charAdapter;
    private final OkHttpClient httpClient = new OkHttpClient();
    private final Gson gson = new Gson();

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_main);

        initViews();
        loadSettings();
        loadCharacters();
    }

    private void initViews() {
        etServerIp = findViewById(R.id.et_server_ip);
        etServerPort = findViewById(R.id.et_server_port);
        etNickname = findViewById(R.id.et_nickname);
        spinnerCharacter = findViewById(R.id.spinner_character);
        btnConnect = findViewById(R.id.btn_connect);
        tvStatus = findViewById(R.id.tv_status);
        progressBar = findViewById(R.id.progress_bar);

        charAdapter = new ArrayAdapter<>(this,
                android.R.layout.simple_spinner_item, characterNames);
        charAdapter.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item);
        spinnerCharacter.setAdapter(charAdapter);

        btnConnect.setOnClickListener(v -> onConnect());
    }

    private void loadSettings() {
        SharedPreferences prefs = getSharedPreferences(PREFS_NAME, MODE_PRIVATE);
        etServerIp.setText(prefs.getString(KEY_HOST, ""));
        etServerPort.setText(prefs.getString(KEY_PORT, "8080"));
        etNickname.setText(prefs.getString(KEY_NICKNAME, ""));

        String savedChar = prefs.getString(KEY_CHARACTER, "爱莉希雅");
        // Will be selected after characters load
    }

    private void saveSettings() {
        SharedPreferences prefs = getSharedPreferences(PREFS_NAME, MODE_PRIVATE);
        prefs.edit()
                .putString(KEY_HOST, etServerIp.getText().toString().trim())
                .putString(KEY_PORT, etServerPort.getText().toString().trim())
                .putString(KEY_NICKNAME, etNickname.getText().toString().trim())
                .putString(KEY_CHARACTER, spinnerCharacter.getSelectedItem() != null ?
                        spinnerCharacter.getSelectedItem().toString() : "爱莉希雅")
                .apply();
    }

    private void loadCharacters() {
        String host = etServerIp.getText().toString().trim();
        String port = etServerPort.getText().toString().trim();

        if (TextUtils.isEmpty(host)) {
            // 默认角色列表
            characterNames.clear();
            characterNames.add("爱莉希雅");
            characterNames.add("流萤");
            characterNames.add("爱弥斯");
            characterNames.add("若曦");
            charAdapter.notifyDataSetChanged();
            restoreCharacterSelection();
            return;
        }

        setLoading(true);
        tvStatus.setText("正在获取角色列表...");

        new Thread(() -> {
            try {
                String url = "http://" + host + ":" + port + "/api/characters";
                Request request = new Request.Builder().url(url).build();
                Response response = httpClient.newCall(request).execute();

                if (response.isSuccessful() && response.body() != null) {
                    String body = response.body().string();
                    JsonObject data = gson.fromJson(body, JsonObject.class);

                    JsonObject chars = data.getAsJsonObject("characters");
                    if (chars != null) {
                        characterNames.clear();
                        chars.keySet().forEach(characterNames::add);
                    }

                    runOnUiThread(() -> {
                        charAdapter.notifyDataSetChanged();
                        restoreCharacterSelection();
                        tvStatus.setText("角色列表已加载 ✓");
                    });
                } else {
                    throw new IOException("HTTP " + response.code());
                }
            } catch (Exception e) {
                // 使用默认角色
                if (characterNames.isEmpty()) {
                    characterNames.add("爱莉希雅");
                    characterNames.add("流萤");
                    characterNames.add("爱弥斯");
                    characterNames.add("若曦");
                }
                runOnUiThread(() -> {
                    charAdapter.notifyDataSetChanged();
                    restoreCharacterSelection();
                    tvStatus.setText("⚠ 无法连接服务器获取角色，使用默认列表");
                });
            } finally {
                runOnUiThread(() -> setLoading(false));
            }
        }).start();
    }

    private void restoreCharacterSelection() {
        SharedPreferences prefs = getSharedPreferences(PREFS_NAME, MODE_PRIVATE);
        String saved = prefs.getString(KEY_CHARACTER, "爱莉希雅");
        int index = characterNames.indexOf(saved);
        if (index >= 0) {
            spinnerCharacter.setSelection(index);
        }
    }

    private void onConnect() {
        String host = etServerIp.getText().toString().trim();
        String port = etServerPort.getText().toString().trim();
        String character = spinnerCharacter.getSelectedItem() != null ?
                spinnerCharacter.getSelectedItem().toString() : "爱莉希雅";
        String nickname = etNickname.getText().toString().trim();

        if (TextUtils.isEmpty(host)) {
            Toast.makeText(this, "请输入服务器 IP 地址", Toast.LENGTH_SHORT).show();
            return;
        }
        if (TextUtils.isEmpty(port)) {
            Toast.makeText(this, "请输入端口号", Toast.LENGTH_SHORT).show();
            return;
        }

        // 保存设置
        saveSettings();

        // 跳转到聊天界面
        Intent intent = new Intent(this, ChatActivity.class);
        intent.putExtra("server_host", host);
        intent.putExtra("server_port", Integer.parseInt(port));
        intent.putExtra("character", character);
        intent.putExtra("nickname", nickname);
        startActivity(intent);
    }

    private void setLoading(boolean loading) {
        progressBar.setVisibility(loading ? View.VISIBLE : View.GONE);
        btnConnect.setEnabled(!loading);
    }
}
