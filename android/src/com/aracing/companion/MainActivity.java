package com.aracing.companion;

import android.app.Activity;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Color;
import android.graphics.Typeface;
import android.net.Uri;
import android.os.Bundle;
import android.text.InputType;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.Locale;

public class MainActivity extends Activity {
    private static final String PREFS = "aracing";
    private static final int BG = Color.rgb(245, 247, 250);
    private static final int CARD = Color.WHITE;
    private static final int TEXT = Color.rgb(28, 32, 38);
    private static final int MUTED = Color.rgb(100, 108, 118);
    private static final int ACCENT = Color.rgb(0, 122, 204);

    private EditText ipInput;
    private EditText portInput;
    private TextView statusView;
    private Button connectButton;
    private volatile boolean connected = false;
    private Thread pollThread;
    private SharedPreferences prefs;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        prefs = getSharedPreferences(PREFS, MODE_PRIVATE);
        setContentView(buildUi());
        statusView.setText("未连接。\n请让手机与运行 PC 客户端的电脑连接同一 Wi-Fi，然后填写电脑的局域网 IP。");
    }

    private View buildUi() {
        ScrollView scroll = new ScrollView(this);
        scroll.setBackgroundColor(BG);
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        int pad = dp(20);
        root.setPadding(pad, pad, pad, pad);
        scroll.addView(root, new ViewGroup.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        TextView title = new TextView(this);
        title.setText("ARacing 伴侣");
        title.setTextSize(26);
        title.setTypeface(Typeface.DEFAULT_BOLD);
        title.setTextColor(TEXT);
        root.addView(title);

        TextView subtitle = new TextView(this);
        subtitle.setText("v" + BuildConfig.VERSION + " · 只读状态面板 · 不发送控制指令");
        subtitle.setTextSize(13);
        subtitle.setTextColor(MUTED);
        subtitle.setPadding(0, dp(4), 0, dp(14));
        root.addView(subtitle);

        LinearLayout connectCard = card();
        LinearLayout ipRow = horizontal();
        TextView ipLabel = label("PC IP");
        ipLabel.setWidth(dp(52));
        ipRow.addView(ipLabel);
        ipInput = new EditText(this);
        ipInput.setHint("192.168.1.100");
        ipInput.setSingleLine(true);
        ipInput.setText(prefs.getString("ip", "192.168.1.100"));
        ipRow.addView(ipInput, new LinearLayout.LayoutParams(0,
                ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        connectCard.addView(ipRow);

        LinearLayout portRow = horizontal();
        TextView portLabel = label("端口");
        portLabel.setWidth(dp(52));
        portRow.addView(portLabel);
        portInput = new EditText(this);
        portInput.setText(prefs.getString("port", "8765"));
        portInput.setInputType(InputType.TYPE_CLASS_NUMBER);
        portInput.setSingleLine(true);
        portRow.addView(portInput, new LinearLayout.LayoutParams(0,
                ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        connectCard.addView(portRow);

        LinearLayout buttonRow = horizontal();
        connectButton = button("连接");
        connectButton.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                if (connected) {
                    disconnect();
                } else {
                    connect();
                }
            }
        });
        buttonRow.addView(connectButton, new LinearLayout.LayoutParams(0,
                ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        Button refresh = button("刷新");
        refresh.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                if (connected) {
                    fetchOnce();
                } else {
                    connect();
                }
            }
        });
        LinearLayout.LayoutParams refreshParams = new LinearLayout.LayoutParams(0,
                ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
        refreshParams.setMargins(dp(10), 0, 0, 0);
        buttonRow.addView(refresh, refreshParams);
        connectCard.addView(buttonRow);
        root.addView(connectCard);

        TextView statusTitle = new TextView(this);
        statusTitle.setText("实时状态");
        statusTitle.setTextSize(16);
        statusTitle.setTypeface(Typeface.DEFAULT_BOLD);
        statusTitle.setTextColor(TEXT);
        statusTitle.setPadding(0, dp(18), 0, dp(8));
        root.addView(statusTitle);

        statusView = new TextView(this);
        statusView.setTextSize(14);
        statusView.setTextColor(TEXT);
        statusView.setTypeface(Typeface.MONOSPACE);
        statusView.setBackgroundColor(CARD);
        statusView.setPadding(dp(14), dp(14), dp(14), dp(14));
        statusView.setTextIsSelectable(true);
        root.addView(statusView);

        TextView helpTitle = new TextView(this);
        helpTitle.setText("使用步骤");
        helpTitle.setTextSize(16);
        helpTitle.setTypeface(Typeface.DEFAULT_BOLD);
        helpTitle.setTextColor(TEXT);
        helpTitle.setPadding(0, dp(18), 0, dp(8));
        root.addView(helpTitle);

        TextView help = new TextView(this);
        help.setTextSize(14);
        help.setTextColor(TEXT);
        help.setLineSpacing(0f, 1.25f);
        help.setBackgroundColor(CARD);
        help.setPadding(dp(14), dp(14), dp(14), dp(14));
        help.setText(
                "1. 在 PC 上运行 ARacing（config.yaml 中 companion.enabled=true）。\n" +
                "2. PC 与手机连接同一个 Wi-Fi。\n" +
                "3. 在 PC 终端查看本机局域网 IP（ipconfig）。\n" +
                "4. 在上方填写该 IP 与端口 8765，点击连接。\n\n" +
                "状态页只读；自动驾驶仍由 PC 端控制。\n" +
                "FH5 需开启 Data Out，并在赛道上启动 PC 端。");
        root.addView(help);

        TextView downloadTitle = new TextView(this);
        downloadTitle.setText("下载 PC 客户端");
        downloadTitle.setTextSize(16);
        downloadTitle.setTypeface(Typeface.DEFAULT_BOLD);
        downloadTitle.setTextColor(TEXT);
        downloadTitle.setPadding(0, dp(18), 0, dp(8));
        root.addView(downloadTitle);

        Button github = button("GitHub Releases");
        github.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                openUrl(BuildConfig.RELEASE_URL);
            }
        });
        root.addView(github);

        Button mirror = button("国内加速镜像");
        mirror.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                openUrl(BuildConfig.MIRROR_PREFIX + BuildConfig.RELEASE_URL);
            }
        });
        LinearLayout.LayoutParams mirrorParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        mirrorParams.setMargins(0, dp(8), 0, 0);
        root.addView(mirror, mirrorParams);

        TextView footer = new TextView(this);
        footer.setText("ARacing Project · 单人/离线使用 · 在线模式请自行评估反作弊风险");
        footer.setTextSize(11);
        footer.setTextColor(MUTED);
        footer.setPadding(0, dp(16), 0, dp(24));
        root.addView(footer);

        return scroll;
    }

    private LinearLayout card() {
        LinearLayout layout = new LinearLayout(this);
        layout.setOrientation(LinearLayout.VERTICAL);
        layout.setBackgroundColor(CARD);
        layout.setPadding(dp(14), dp(14), dp(14), dp(14));
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        params.setMargins(0, 0, 0, dp(10));
        layout.setLayoutParams(params);
        return layout;
    }

    private LinearLayout horizontal() {
        LinearLayout layout = new LinearLayout(this);
        layout.setOrientation(LinearLayout.HORIZONTAL);
        layout.setGravity(android.view.Gravity.CENTER_VERTICAL);
        layout.setPadding(0, dp(4), 0, dp(4));
        return layout;
    }

    private TextView label(String text) {
        TextView view = new TextView(this);
        view.setText(text);
        view.setTextSize(14);
        view.setTextColor(MUTED);
        return view;
    }

    private Button button(String text) {
        Button button = new Button(this);
        button.setText(text);
        button.setAllCaps(false);
        button.setTextColor(Color.WHITE);
        button.setBackgroundColor(ACCENT);
        return button;
    }

    private int dp(int value) {
        return Math.round(getResources().getDisplayMetrics().density * value);
    }

    private void connect() {
        final String host = ipInput.getText().toString().trim();
        final String port = portInput.getText().toString().trim();
        if (host.isEmpty() || port.isEmpty()) {
            statusView.setText("请填写 PC 的 IP 和端口。");
            return;
        }
        prefs.edit().putString("ip", host).putString("port", port).apply();
        disconnect();
        connected = true;
        connectButton.setText("断开");
        statusView.setText("正在连接 " + host + ":" + port + " ...");
        pollThread = new Thread(new Runnable() {
            @Override
            public void run() {
                while (connected) {
                    fetch(host, port);
                    try {
                        Thread.sleep(1000);
                    } catch (InterruptedException ignored) {
                        break;
                    }
                }
            }
        }, "aracing-poll");
        pollThread.start();
    }

    private void fetchOnce() {
        final String host = ipInput.getText().toString().trim();
        final String port = portInput.getText().toString().trim();
        if (host.isEmpty() || port.isEmpty()) {
            return;
        }
        new Thread(new Runnable() {
            @Override
            public void run() {
                fetch(host, port);
            }
        }, "aracing-fetch").start();
    }

    private void fetch(String host, String port) {
        String text;
        try {
            URL url = new URL("http://" + host + ":" + port + "/status");
            HttpURLConnection connection = (HttpURLConnection) url.openConnection();
            connection.setConnectTimeout(1500);
            connection.setReadTimeout(1500);
            connection.setRequestProperty("Accept", "application/json");
            BufferedReader reader = new BufferedReader(
                    new InputStreamReader(connection.getInputStream(), "UTF-8"));
            StringBuilder builder = new StringBuilder();
            String line;
            while ((line = reader.readLine()) != null) {
                builder.append(line);
            }
            reader.close();
            connection.disconnect();
            JSONObject json = new JSONObject(builder.toString());
            text = formatStatus(json, host, port);
        } catch (Exception exc) {
            text = "连接失败: " + exc.getClass().getSimpleName() + "\n" +
                    "检查 PC 状态服务、IP、端口和同一 Wi-Fi。";
        }
        final String finalText = text;
        runOnUiThread(new Runnable() {
            @Override
            public void run() {
                if (connected) {
                    statusView.setText(finalText);
                }
            }
        });
    }

    private String formatStatus(JSONObject json, String host, String port) {
        StringBuilder out = new StringBuilder();
        boolean paused = json.optBoolean("paused");
        boolean focused = json.optBoolean("focused", true);
        boolean raceOn = json.optBoolean("race_on");
        String mode = json.optString("mode", "-");
        String state;
        if (paused) {
            state = "已暂停";
        } else if (!focused) {
            state = "等待游戏窗口";
        } else if (!raceOn) {
            state = "等待比赛开始";
        } else {
            state = "行驶中";
        }
        out.append(String.format(Locale.US, "连接: %s:%s\n", host, port));
        out.append("状态: ").append(state).append("\n");
        out.append(String.format(Locale.US, "速度: %.0f km/h   目标: %.0f km/h\n",
                json.optDouble("speed_kmh", 0), json.optDouble("target_speed_kmh", 0)));
        out.append(String.format(Locale.US, "FPS: %.1f   遥测: %s   比赛: %s\n",
                json.optDouble("fps", 0),
                json.optBoolean("telemetry") ? "正常" : "无",
                raceOn ? "进行中" : "未开始"));
        out.append(String.format(Locale.US, "路面: %s (%.2f)\n",
                json.optBoolean("road_valid") ? "正常" : "丢失",
                json.optDouble("road_confidence", 0)));
        out.append("模式: ").append(mode).append("\n");
        if (json.optBoolean("map_available")) {
            out.append(String.format(Locale.US, "地图: %.0f / %.0f m   限速 %.0f km/h\n",
                    json.optDouble("map_progress_m", 0),
                    json.optDouble("track_length_m", 0),
                    json.optDouble("map_limit_kmh", 0)));
        } else {
            out.append("地图: 未启用\n");
        }
        out.append(String.format(Locale.US, "转向: %+.2f   油门: %.2f   刹车: %.2f\n",
                json.optDouble("steer", 0),
                json.optDouble("throttle", 0),
                json.optDouble("brake", 0)));
        out.append("版本: ").append(json.optString("version", "-"));
        return out.toString();
    }

    private void disconnect() {
        connected = false;
        if (pollThread != null) {
            pollThread.interrupt();
            pollThread = null;
        }
        if (connectButton != null) {
            connectButton.setText("连接");
        }
    }

    private void openUrl(String url) {
        try {
            startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(url)));
        } catch (Exception ignored) {
        }
    }

    @Override
    protected void onDestroy() {
        disconnect();
        super.onDestroy();
    }
}
