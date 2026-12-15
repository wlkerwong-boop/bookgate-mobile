package org.bookgate.mobile;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.res.ColorStateList;
import android.database.Cursor;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.Bundle;
import android.provider.OpenableColumns;
import android.text.InputType;
import android.util.Log;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowManager;
import android.view.inputmethod.InputMethodManager;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.webkit.WebResourceRequest;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import com.chaquo.python.PyException;
import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.UUID;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import java.util.concurrent.Callable;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

public final class MainActivity extends Activity {
    private static final int PAPER = Color.rgb(246, 242, 233);
    private static final int WHITE = Color.rgb(255, 253, 248);
    private static final int INK = Color.rgb(34, 43, 37);
    private static final int GREEN = Color.rgb(49, 92, 76);
    private static final int SECONDARY = Color.rgb(84, 94, 85);
    private static final int LINE = Color.rgb(222, 218, 206);

    private static final int FIND = 0;
    private static final int NOTES = 1;
    private static final int TRANSLATE = 2;
    private static final int PICK_BASE = 100;
    private static final long MAX_EPUB = 64L * 1024 * 1024;
    private static final String[] TABS = {"找书", "读书笔记", "双向翻译"};

    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    private final File[] books = new File[TABS.length];
    private final JSONObject[] bookInfo = new JSONObject[TABS.length];
    private final String[] status = new String[TABS.length];
    private SharedPreferences preferences;
    private LocalKey key;
    private int tab = NOTES;
    private boolean busy;
    private LinearLayout page;
    private TextView statusView;
    private EditText projects;
    private EditText outline;
    private EditText source;
    private EditText terms;
    private String projectDraft = "";
    private String outlineDraft = "";
    private String sourceDraft = "";
    private String termsDraft = "";
    private String direction = "en2zh";
    private String approved = "";
    private WebView diagram;

    @Override
    public void onCreate(Bundle state) {
        super.onCreate(state);
        preferences = getSharedPreferences("bookgate", MODE_PRIVATE);
        key = new LocalKey(this);
        projectDraft = preferences.getString("projects", "");
        if (state != null) {
            tab = state.getInt("tab", NOTES);
        }
        for (int i = 0; i < TABS.length; i++) {
            String id = preferences.getString("book-" + i, "");
            if (!id.isEmpty()) {
                File root = new File(getFilesDir(), id);
                try {
                    bookInfo[i] = new JSONObject(readText(new File(root, "mobile.json")));
                    books[i] = root;
                } catch (Exception ignored) {
                    status[i] = "上次的文件无法读取，请重新导入。";
                }
            }
        }
        if (bookInfo[NOTES] != null) {
            outlineDraft = preferences.getString("outline", bookInfo[NOTES].optString("outline"));
        }
        showPage();
    }

    @Override
    protected void onSaveInstanceState(Bundle state) {
        super.onSaveInstanceState(state);
        state.putInt("tab", tab);
    }

    @Override
    protected void onDestroy() {
        worker.shutdown();
        super.onDestroy();
    }

    private void rememberDrafts() {
        if (projects != null) {
            projectDraft = projects.getText().toString();
            outlineDraft = outline.getText().toString();
        }
        if (source != null) {
            sourceDraft = source.getText().toString();
            termsDraft = terms.getText().toString();
        }
    }

    private void showPage() {
        if (diagram != null) {
            diagram.destroy();
            diagram = null;
        }
        projects = null;
        outline = null;
        source = null;
        terms = null;

        LinearLayout shell = column();
        shell.setBackgroundColor(PAPER);
        shell.setPadding(dp(20), dp(13), dp(20), 0);
        shell.setFocusableInTouchMode(true);
        setContentView(shell);

        TextView brand = label("Bookgate", 29, INK);
        brand.setTypeface(Typeface.create("serif", Typeface.BOLD));
        shell.addView(brand);
        LinearLayout tabs = new LinearLayout(this);
        LinearLayout.LayoutParams tabRow = new LinearLayout.LayoutParams(-1, -2);
        tabRow.setMargins(0, dp(12), 0, dp(7));
        shell.addView(tabs, tabRow);
        for (int i = 0; i < TABS.length; i++) {
            final int selected = i;
            Button button = makeButton(TABS[i], tab == i);
            LinearLayout.LayoutParams placement = new LinearLayout.LayoutParams(0, dp(47), 1);
            placement.setMargins(i == 0 ? 0 : dp(5), 0, 0, 0);
            tabs.addView(button, placement);
            button.setOnClickListener(view -> {
                if (busy || selected == tab) return;
                rememberDrafts();
                hideKeyboard();
                tab = selected;
                showPage();
            });
        }

        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        shell.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1));
        page = column();
        page.setPadding(0, dp(8), 0, dp(24));
        scroll.addView(page);
        heading(TABS[tab]);
        action("上传已有电子书", false, () -> chooseBook(tab));

        statusView = label("", 14, GREEN);
        add(statusView, 8);
        setStatus(status[tab]);
        if (bookInfo[tab] != null) {
            renderBookSummary(bookInfo[tab]);
        }
        switch (tab) {
            case FIND: showFind(); break;
            case NOTES: showNotes(); break;
            case TRANSLATE: showTranslation(); break;
            default: throw new IllegalStateException();
        }
        shell.requestFocus();
    }

    private void showFind() {
        section("找书清单");
        add(label("公版书库\n通常免登录，可找 EPUB 或纯文本，先核对版权地。", 15, INK), 10);
        add(label("GitHub 公版库\n通常免登录，留意 EPUB 成品与源码的区别。", 15, INK), 10);
        add(label("古籍站\n版本、标点与校勘情况各异，下载前核对底本。", 15, INK), 10);
        add(label("账号型书库\n使用自己的合法账号取得文件，再从本机导入。", 15, INK), 10);
    }

    private void showNotes() {
        section("我的项目");
        projects = field("一行一个自己正在做的项目", projectDraft, 2, 4);
        action("保存我的项目", false, () -> {
            rememberDrafts();
            preferences.edit().putString("projects", projectDraft).apply();
            hideKeyboard();
            setStatus(projectDraft.trim().isEmpty() ? "本机项目已清空。" : "我的项目已保存在本机。");
        });

        action("切分三段笔记任务", true, () -> {
            rememberDrafts();
            if (books[NOTES] == null) {
                setStatus("请先上传已有 EPUB。");
                return;
            }
            if (projectDraft.trim().isEmpty()) {
                setStatus("先填写我的项目，每行一条。");
                return;
            }
            File root = books[NOTES];
            String title = bookInfo[NOTES].optString("title");
            String localProjects = projectDraft;
            preferences.edit().putString("projects", localProjects).apply();
            run("正在切分提取、连接、转化任务…", () ->
                python("make_notes", root.getAbsolutePath(), title, localProjects), result -> {
                    JSONArray paths = result.getJSONArray("tasks");
                    preferences.edit().putString("notes-" + root.getName(), result.getString("directory")).apply();
                    setStatus("已生成 " + paths.length() + " 份任务及笔记骨架。");
                    Log.i("Bookgate", "notes tasks=" + paths.length());
                    showPage();
                    showTaskList(paths, result.getString("note"), result.getString("map"));
                });
        });
        File root = books[NOTES];
        String savedDirectory = root == null ? "" : preferences.getString("notes-" + root.getName(), "");
        File output = savedDirectory.isEmpty() ? null : new File(root, savedDirectory);
        if (output != null && output.isDirectory()) {
            String note = new File(output, bookInfo[NOTES].optString("title") + "-读书笔记.md").getAbsolutePath();
            String map = new File(output, "导图大纲.md").getAbsolutePath();
            File[] taskFiles = new File(output, "加工任务").listFiles(file -> file.getName().endsWith(".md"));
            if (taskFiles != null && taskFiles.length > 0) {
                java.util.Arrays.sort(taskFiles);
                JSONArray saved = new JSONArray();
                for (File file : taskFiles) saved.put(file.getAbsolutePath());
                action("查看已生成的任务", false, () -> showTaskList(saved, note, map));
            }
        }

        section("思维导图");
        outline = field("# 书名\n## 主题\n- 核心论点", outlineDraft, 3, 6);
        action("查看横向导图", false, () -> {
            rememberDrafts();
            String markdown = outlineDraft;
            run("正在绘制导图…", () -> python("render_map", markdown), result -> {
                preferences.edit().putString("outline", markdown).apply();
                setStatus("已绘制 " + result.getInt("nodes") + " 个节点。");
                Log.i("Bookgate", "map nodes=" + result.getInt("nodes")
                        + " width=" + result.getInt("width") + " height=" + result.getInt("height"));
                showMap(result);
            });
        });

        section("全书导图（通读 → 归纳 → 成图）");
        add(label("导图与读书笔记同源：都由本机归纳 JSON（book-notes.json）生成，改数据两处同步。", 14, SECONDARY), 6);
        if (!key.isSaved()) {
            add(label("归纳全书需要你自己的 DeepSeek key：仅加密保存在本机，只随你的点击发往 DeepSeek。", 14, SECONDARY), 6);
        }
        action("设置本机 DeepSeek key", false, this::showKeyDialog);
        action("① 逐章提取（通读全书）", false, () -> {
            rememberDrafts();
            if (books[NOTES] == null) {
                setStatus("请先上传已有电子书。");
                return;
            }
            if (!key.isSaved()) {
                setStatus("请先设置本机 DeepSeek key，再继续逐章提取。");
                return;
            }
            File notesRoot = books[NOTES];
            int total = bookInfo[NOTES].optInt("chapters");
            run("正在逐章提取（共 " + total + " 章），逐字校验出处与引文…", () ->
                    python("run_extraction", notesRoot.getAbsolutePath(), key.read()), result -> {
                setStatus("逐章提取完成：" + result.getInt("chapters") + " 章，成果已存入本机，笔记与导图共用。");
                Log.i("Bookgate", "extraction chapters=" + result.getInt("chapters")
                        + " reused=" + result.optBoolean("reused"));
                showPage();
            });
        });
        action("② 归纳成图", true, () -> {
            rememberDrafts();
            if (books[NOTES] == null) {
                setStatus("请先上传已有电子书。");
                return;
            }
            if (!key.isSaved()) {
                setStatus("请先设置本机 DeepSeek key，再继续全书归纳。");
                return;
            }
            File notesRoot = books[NOTES];
            run("正在归纳全书：主题聚类、跨连接与五闸校验，通过才成图…", () ->
                    python("induction", notesRoot.getAbsolutePath(), key.read()), result -> {
                setStatus("归纳完成：" + result.getString("thesis"));
                Log.i("Bookgate", "induction branches=" + result.getJSONArray("branches").length()
                        + " connections=" + result.getJSONArray("connections").length()
                        + " revision=" + result.optInt("revision"));
                try {
                    showInducedMap(result);
                } catch (Exception error) {
                    report(error);
                }
            });
        });
        File bookRoot = books[NOTES];
        if (bookRoot != null) {
            try {
                JSONObject notesState = python("book_notes", bookRoot.getAbsolutePath());
                if (notesState.optBoolean("present")) {
                    JSONObject stage = notesState.getJSONObject("stage");
                    StringBuilder line = new StringBuilder("归纳状态：提取 ")
                            .append(stage.optString("extraction")).append(" · 成图 ")
                            .append(stage.optString("structure"));
                    if (!notesState.optString("thesis").isEmpty()) {
                        line.append(" · 命题「").append(notesState.getString("thesis")).append("」");
                    }
                    add(label(line.toString(), 14, SECONDARY), 6);
                }
            } catch (Exception ignored) {
                // 状态行失败不阻断页面
            }
        }
    }

    private void showTranslation() {
        section("翻译方向");
        LinearLayout directions = new LinearLayout(this);
        add(directions, 7);
        for (String option : new String[]{"en2zh", "zh2en"}) {
            Button control = makeButton(option.equals("en2zh") ? "英 → 中" : "中 → 英", direction.equals(option));
            LinearLayout.LayoutParams size = new LinearLayout.LayoutParams(0, dp(46), 1);
            size.setMargins(0, 0, dp(5), 0);
            directions.addView(control, size);
            control.setOnClickListener(view -> {
                if (busy || direction.equals(option)) return;
                rememberDrafts();
                hideKeyboard();
                direction = option;
                approved = "";
                status[TRANSLATE] = "";
                showPage();
            });
        }
        source = field("输入短段原文，空行分段", sourceDraft, 3, 7);
        terms = field("词表（可选） 原词=固定译法", termsDraft, 1, 3);

        action(key.isSaved() ? "管理本机 DeepSeek key" : "设置本机 DeepSeek key", false, this::showKeyDialog);
        action("翻译并过闸", true, () -> translate(false));
        if (BuildConfig.LOCAL_TEST_ENGINE) {
            action("本机模型 · 验证用", false, () -> translate(true));
        }
        if (!approved.isEmpty()) {
            section("通过闸门的译文");
            TextView text = label(approved, 17, INK);
            text.setTextIsSelectable(true);
            add(text, 10);
        }
    }

    private void translate(boolean local) {
        rememberDrafts();
        String input = sourceDraft;
        String glossary = termsDraft;
        String selected = direction;
        approved = "";
        showPage();
        run("正在翻译并检查逐段闸门…", () -> local
                ? python("translate_local_test", input, selected, glossary)
                : python("translate_online", input, selected, glossary, key.read()), result -> {
            JSONArray errors = result.getJSONArray("errors");
            if (errors.length() != 0) {
                StringBuilder issues = new StringBuilder("闸门未通过");
                for (int i = 0; i < errors.length(); i++) {
                    issues.append("\n").append(errors.getString(i));
                }
                setStatus(issues.toString());
                Log.i("Bookgate", "translation direction=" + selected + " rejected checks=" + errors.length());
                return;
            }
            approved = result.getString("text");
            setStatus("闸门通过。");
            Log.i("Bookgate", "translation direction=" + selected + " passed");
            rememberDrafts();
            showPage();
        });
    }

    private void showKeyDialog() {
        if (busy) return;
        EditText entry = new EditText(this);
        entry.setSingleLine();
        entry.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD);
        entry.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO);
        entry.setSaveEnabled(false);
        entry.setHint("粘贴你的 DeepSeek key");
        AlertDialog dialog = new AlertDialog.Builder(this)
                .setTitle("本机 DeepSeek key")
                .setMessage("加密保存在此设备，仅用于直接向 DeepSeek 发起你请求的翻译。")
                .setView(entry)
                .setNegativeButton("取消", null)
                .setNeutralButton("清除", (d, which) -> saveKey(""))
                .setPositiveButton("保存", (d, which) -> {
                    String value = entry.getText().toString().trim();
                    entry.getText().clear();
                    if (!value.isEmpty()) saveKey(value);
                })
                .create();
        dialog.getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
        dialog.show();
    }

    private void saveKey(String value) {
        rememberDrafts();
        run("正在更新本机设置…", () -> {
            key.save(value);
            return new JSONObject();
        }, result -> {
            setStatus(value.isEmpty() ? "本机 key 已清除。" : "key 已加密保存在本机。");
            showPage();
        });
    }

    private void chooseBook(int feature) {
        if (busy) return;
        rememberDrafts();
        Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT);
        intent.addCategory(Intent.CATEGORY_OPENABLE);
        intent.setType("*/*");
        intent.putExtra(Intent.EXTRA_MIME_TYPES, new String[]{
            "application/epub+zip", "application/pdf", "application/octet-stream", "application/zip"
        });
        try {
            startActivityForResult(intent, PICK_BASE + feature);
        } catch (android.content.ActivityNotFoundException error) {
            setStatus("此设备没有可用的系统文件选择器。");
        }
    }

    @Override
    protected void onActivityResult(int request, int resultCode, Intent data) {
        super.onActivityResult(request, resultCode, data);
        int feature = request - PICK_BASE;
        if (feature < 0 || feature >= TABS.length || resultCode != RESULT_OK || data == null
                || data.getData() == null) return;
        tab = feature;
        Uri uri = data.getData();
        File root = new File(getFilesDir(), "book-" + UUID.randomUUID());
        run("正在从设备导入并抽取书籍…", () -> {
            String name = displayName(uri);
            if (!root.mkdir()) throw new IOException("Could not allocate import directory");
            String safe = name.replace("/", "_").replace("\\", "_");
            if (!safe.toLowerCase().endsWith(".epub") && !safe.toLowerCase().endsWith(".pdf")) {
                safe = safe + ".epub";
            }
            File file = new File(root, safe);
            try {
                copyBook(uri, file);
                return python("import_book", file.getAbsolutePath(), root.getAbsolutePath(), name);
            } catch (Exception failure) {
                deleteImport(root);
                throw failure;
            }
        }, result -> {
            books[feature] = root;
            bookInfo[feature] = result;
            SharedPreferences.Editor changes = preferences.edit().putString("book-" + feature, root.getName());
            if (feature == NOTES) {
                outlineDraft = result.optString("outline");
                changes.remove("outline");
            } else if (feature == TRANSLATE) {
                sourceDraft = result.optString("preview");
                approved = "";
            }
            changes.apply();
            status[feature] = "已导入";
            Log.i("Bookgate", "import feature=" + feature + " chapters=" + result.getInt("chapters")
                    + " paragraphs=" + result.getInt("paras"));
            showPage();
        });
    }

    private String displayName(Uri uri) {
        try (Cursor row = getContentResolver().query(uri, new String[]{OpenableColumns.DISPLAY_NAME}, null, null, null)) {
            if (row != null && row.moveToFirst() && row.getString(0) != null) {
                return row.getString(0);
            }
        }
        return "电子书.epub";
    }

    private void copyBook(Uri uri, File file) throws IOException {
        try (InputStream input = getContentResolver().openInputStream(uri);
             FileOutputStream output = new FileOutputStream(file)) {
            if (input == null) throw new IOException("Document stream unavailable");
            byte[] buffer = new byte[32768];
            long total = 0;
            int count;
            while ((count = input.read(buffer)) != -1) {
                total += count;
                if (total > MAX_EPUB) throw new IllegalArgumentException("电子书文件超过 64 MB。");
                output.write(buffer, 0, count);
            }
        }
    }

    private static void deleteImport(File file) {
        File[] children = file.listFiles();
        if (children != null) {
            for (File child : children) deleteImport(child);
        }
        file.delete();
    }

    private void renderBookSummary(JSONObject book) {
        String summary = book.optString("title") + "　·　" + book.optInt("chapters") + " 章 / "
                + book.optInt("paras") + " 段";
        TextView text = label(summary, 15, INK);
        text.setPadding(dp(12), dp(10), dp(12), dp(10));
        text.setBackground(shape(WHITE, LINE));
        add(text, 8);
    }

    private void showTaskList(JSONArray paths, String note, String map) {
        String[] choices = new String[paths.length() + 2];
        for (int i = 0; i < paths.length(); i++) choices[i] = new File(paths.optString(i)).getName();
        choices[paths.length()] = "笔记骨架";
        choices[paths.length() + 1] = "导图大纲任务";
        new AlertDialog.Builder(this)
                .setTitle("阅读加工结果")
                .setItems(choices, (dialog, selected) -> {
                    String path = selected < paths.length() ? paths.optString(selected)
                            : selected == paths.length() ? note : map;
                    showTask(new File(path));
                })
                .setNegativeButton("关闭", null)
                .show();
    }

    private void showTask(File file) {
        run("正在打开任务…", () -> new JSONObject().put("task", readText(file)), result -> {
            setStatus("已打开加工结果。");
            ScrollView scroll = new ScrollView(this);
            TextView body = label(result.getString("task"), 16, INK);
            body.setPadding(dp(19), dp(10), dp(19), dp(10));
            body.setTextIsSelectable(true);
            scroll.addView(body);
            new AlertDialog.Builder(this).setTitle(file.getName()).setView(scroll)
                    .setPositiveButton("关闭", null).show();
        });
    }

    private void showMap(JSONObject result) throws Exception {
        LinearLayout view = column();
        WebView web = new WebView(this);
        diagram = web;
        WebSettings settings = web.getSettings();
        settings.setJavaScriptEnabled(false);
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(false);
        settings.setBlockNetworkLoads(true);
        settings.setSupportZoom(true);
        settings.setBuiltInZoomControls(true);
        settings.setDisplayZoomControls(false);
        settings.setUseWideViewPort(true);
        settings.setLoadWithOverviewMode(true);
        if (BuildConfig.LOCAL_TEST_ENGINE) {
            web.setOnScrollChangeListener((v, x, y, oldX, oldY) -> {
                if (Math.abs(x - oldX) >= 20) Log.i("Bookgate", "map horizontal scroll x=" + x);
            });
        }

        LinearLayout controls = new LinearLayout(this);
        controls.setGravity(Gravity.CENTER);
        for (String symbol : new String[]{"−", "+"}) {
            Button zoom = makeButton(symbol, false);
            zoom.setContentDescription(symbol.equals("+") ? "放大导图" : "缩小导图");
            controls.addView(zoom, new LinearLayout.LayoutParams(dp(70), dp(46)));
            zoom.setOnClickListener(v -> {
                boolean changed = symbol.equals("+") ? web.zoomIn() : web.zoomOut();
                Log.i("Bookgate", "map zoom " + (symbol.equals("+") ? "in" : "out") + " changed=" + changed);
            });
        }
        view.addView(controls);
        view.addView(web, new LinearLayout.LayoutParams(-1, dp(390)));
        web.loadDataWithBaseURL(null, "<!doctype html><html lang='zh'><meta name='viewport' "
                + "content='width=" + result.getInt("width") + ", maximum-scale=5, user-scalable=yes'>"
                + "<meta http-equiv='Content-Security-Policy' content=\"default-src 'none'; style-src 'unsafe-inline'\">"
                + "<body style='margin:0;background:#FBF7F0'>" + result.getString("svg") + "</body></html>",
                "text/html", "UTF-8", null);
        AlertDialog dialog = new AlertDialog.Builder(this).setTitle("横向思维导图").setView(view)
                .setPositiveButton("返回", null).create();
        dialog.setOnDismissListener(ignored -> {
            diagram = null;
            view.removeView(web);
            web.destroy();
        });
        dialog.show();
    }

    /* ---------- 归纳版导图：分支折叠、点节点看原文出处 ---------- */

    private static final class InducedMapView {
        AlertDialog dialog;
        LinearLayout chips;
        WebView web;
        TextView caption;
    }

    private void showInducedMap(JSONObject result) throws Exception {
        InducedMapView holder = new InducedMapView();
        LinearLayout view = column();
        holder.chips = new LinearLayout(this);
        holder.chips.setOrientation(LinearLayout.VERTICAL);
        view.addView(holder.chips);

        LinearLayout controls = new LinearLayout(this);
        controls.setGravity(Gravity.CENTER);
        view.addView(controls);

        holder.caption = label("", 13, SECONDARY);
        view.addView(holder.caption);

        holder.web = new WebView(this);
        WebSettings settings = holder.web.getSettings();
        settings.setJavaScriptEnabled(false);
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(false);
        settings.setBlockNetworkLoads(true);
        settings.setSupportZoom(true);
        settings.setBuiltInZoomControls(true);
        settings.setDisplayZoomControls(false);
        settings.setUseWideViewPort(true);
        settings.setLoadWithOverviewMode(true);
        holder.web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest request) {
                Uri uri = request.getUrl();
                if ("bookgate.local".equals(uri.getHost()) && "/node".equals(uri.getPath())) {
                    showNodeSource(result, uri.getQueryParameter("id"));
                }
                return true;   // 其余导航一律拦下，导图不联网
            }
        });
        view.addView(holder.web, new LinearLayout.LayoutParams(-1, dp(430)));

        Button expandAll = makeButton("全部展开", false);
        Button collapseAll = makeButton("全部折叠", false);
        Button coverage = makeButton("覆盖核对表", false);
        for (Button control : new Button[]{expandAll, collapseAll, coverage}) {
            controls.addView(control, new LinearLayout.LayoutParams(0, dp(44), 1));
        }
        expandAll.setOnClickListener(v -> rerenderInducedMap(holder, new HashSet<>()));
        collapseAll.setOnClickListener(v -> {
            Set<String> all = new HashSet<>();
            JSONArray branches = result.optJSONArray("branches");
            if (branches != null) {
                for (int i = 0; i < branches.length(); i++) {
                    all.add(branches.optJSONObject(i).optString("id"));
                }
            }
            rerenderInducedMap(holder, all);
        });
        coverage.setOnClickListener(v -> showCoverage(result));

        holder.dialog = new AlertDialog.Builder(this)
                .setTitle("全书思维导图 · " + result.optString("book_title"))
                .setView(view)
                .setPositiveButton("返回", null)
                .create();
        holder.dialog.setOnDismissListener(ignored -> {
            if (holder.web != null) {
                holder.web.destroy();
                holder.web = null;
            }
        });
        holder.dialog.show();
        paintInducedMap(holder, result, new HashSet<>());
    }

    private void rerenderInducedMap(InducedMapView holder, Set<String> collapsed) {
        File root = books[NOTES];
        if (root == null || holder.web == null) return;
        holder.caption.setText("正在重绘导图…");
        StringBuilder csv = new StringBuilder();
        for (String id : collapsed) {
            if (csv.length() > 0) csv.append(",");
            csv.append(id);
        }
        String bookRoot = root.getAbsolutePath();
        String collapsedArg = csv.toString();
        worker.execute(() -> {
            try {
                JSONObject result = python("render_book_map", bookRoot, collapsedArg);
                runOnUiThread(() -> {
                    if (isDestroyed() || holder.web == null) return;
                    paintInducedMap(holder, result, collapsed);
                });
            } catch (Exception error) {
                runOnUiThread(() -> {
                    if (isDestroyed()) return;
                    holder.caption.setText("重绘失败：" + safeMessage(error));
                });
            }
        });
    }

    private void paintInducedMap(InducedMapView holder, JSONObject result, Set<String> collapsed) {
        holder.chips.removeAllViews();
        JSONArray branches = result.optJSONArray("branches");
        if (branches != null) {
            LinearLayout row = null;
            for (int i = 0; i < branches.length(); i++) {
                JSONObject branch = branches.optJSONObject(i);
                if (branch == null) continue;
                if (i % 2 == 0) {
                    row = new LinearLayout(this);
                    holder.chips.addView(row, new LinearLayout.LayoutParams(-1, -2));
                }
                String id = branch.optString("id");
                boolean isCollapsed = collapsed.contains(id);
                Button chip = makeButton((isCollapsed ? "▸ " : "▾ ") + branch.optString("name")
                        + "（" + branch.optJSONArray("chapters").length() + " 章）", !isCollapsed);
                chip.setTextSize(13);
                LinearLayout.LayoutParams size = new LinearLayout.LayoutParams(0, dp(42), 1);
                size.setMargins(dp(3), dp(3), dp(3), dp(3));
                row.addView(chip, size);
                Set<String> next = new HashSet<>(collapsed);
                if (isCollapsed) next.remove(id);
                else next.add(id);
                chip.setOnClickListener(v -> rerenderInducedMap(holder, next));
            }
        }
        loadMapSvg(holder.web, result);
        int visible = result.optJSONArray("visible_node_ids") == null ? 0
                : result.optJSONArray("visible_node_ids").length();
        int connections = result.optJSONArray("connections") == null ? 0
                : result.optJSONArray("connections").length();
        holder.caption.setText("点分支名折叠/展开 · 点图中节点看原文出处 · 可见节点 " + visible
                + " · 跨连接 " + connections + " 条");
    }

    private void loadMapSvg(WebView web, JSONObject result) {
        try {
            web.loadDataWithBaseURL(null, "<!doctype html><html lang='zh'><meta name='viewport' "
                    + "content='width=" + result.getInt("width") + ", maximum-scale=5, user-scalable=yes'>"
                    + "<meta http-equiv='Content-Security-Policy' content=\"default-src 'none'; style-src 'unsafe-inline'\">"
                    + "<body style='margin:0;background:#FBF7F0'>" + result.getString("svg") + "</body></html>",
                    "text/html", "UTF-8", null);
        } catch (Exception error) {
            setStatus("导图加载失败：" + safeMessage(error));
        }
    }

    private void showNodeSource(JSONObject result, String nodeId) {
        JSONObject nodes = result.optJSONObject("nodes");
        JSONObject node = nodes == null ? null : nodes.optJSONObject(nodeId);
        StringBuilder text = new StringBuilder();
        if (node == null) {
            text.append("没有找到这个节点的信息。");
        } else {
            text.append(node.optString("label")).append("\n");
            String kind = node.optString("kind");
            text.append("类型：").append(kind).append("\n");
            JSONArray sources = node.optJSONArray("sources");
            if (sources == null || sources.length() == 0) {
                text.append("（无出处）");
            } else {
                text.append("原文出处：\n");
                for (int i = 0; i < sources.length(); i++) {
                    JSONObject source = sources.optJSONObject(i);
                    if (source == null) continue;
                    text.append("\n").append(i + 1).append("．《").append(source.optString("chapter_title"))
                            .append("》");
                    if (source.optInt("block_index") > 0) {
                        text.append(" · 第 ").append(source.optInt("block_index")).append(" 段");
                    }
                    if (source.optInt("page") > 0) {
                        text.append(" · 第 ").append(source.optInt("page")).append(" 页");
                    }
                    String quote = source.optString("excerpt");
                    if (!quote.isEmpty()) {
                        text.append("\n　").append(quote.length() > 220 ? quote.substring(0, 220) + "…" : quote);
                    }
                }
            }
        }
        ScrollView scroll = new ScrollView(this);
        TextView body = label(text.toString(), 15, INK);
        body.setPadding(dp(19), dp(10), dp(19), dp(10));
        body.setTextIsSelectable(true);
        scroll.addView(body);
        new AlertDialog.Builder(this).setTitle("节点出处").setView(scroll)
                .setPositiveButton("关闭", null).show();
        Log.i("Bookgate", "map node inspected id=" + nodeId);
    }

    private void showCoverage(JSONObject result) {
        JSONArray coverage = result.optJSONArray("coverage");
        if (coverage == null || coverage.length() == 0) {
            setStatus("这本书还没有覆盖核对表。");
            return;
        }
        List<String> rows = new ArrayList<>();
        try {
            for (int i = 0; i < coverage.length(); i++) {
                JSONObject row = coverage.getJSONObject(i);
                rows.add((row.optBoolean("covered") ? "✓ " : "✗ ") + row.optString("title")
                        + "（" + row.optString("chapter_id") + " · 引用 "
                        + row.optJSONArray("citations").length() + " 处）");
            }
        } catch (Exception error) {
            setStatus("覆盖核对表读取失败：" + safeMessage(error));
            return;
        }
        new AlertDialog.Builder(this).setTitle("覆盖核对表（每章都进图才算过）")
                .setItems(rows.toArray(new String[0]), null)
                .setPositiveButton("关闭", null).show();
        Log.i("Bookgate", "coverage rows=" + rows.size());
    }

    private String safeMessage(Exception error) {
        String message = error.getMessage();
        if (error instanceof PyException && message != null) {
            return message.replaceFirst("^[A-Za-z_][\\w.]*: ", "");
        }
        return message == null ? "未知错误" : message;
    }

    private static JSONObject python(String function, Object... values) throws Exception {
        return new JSONObject(Python.getInstance().getModule("mobile_core").callAttr(function, values).toString());
    }

    @FunctionalInterface
    private interface ResultAction {
        void finish(JSONObject result) throws Exception;
    }

    private void run(String progress, Callable<JSONObject> operation, ResultAction onResult) {
        if (busy) return;
        busy = true;
        hideKeyboard();
        setStatus(progress);
        worker.execute(() -> {
            try {
                if (!Python.isStarted()) Python.start(new AndroidPlatform(getApplicationContext()));
                JSONObject result = operation.call();
                runOnUiThread(() -> {
                    if (isDestroyed()) return;
                    busy = false;
                    try {
                        onResult.finish(result);
                    } catch (Exception error) {
                        report(error);
                    }
                });
            } catch (Exception error) {
                runOnUiThread(() -> {
                    if (isDestroyed()) return;
                    busy = false;
                    report(error);
                });
            }
        });
    }

    private void report(Exception error) {
        String message = error.getMessage();
        if (error instanceof PyException && message != null) {
            // Python 异常带「类名: 正文」前缀（ValueError / ScannedPdfError…），统一剥掉类名露正文
            setStatus(message.replaceFirst("^[A-Za-z_][\\w.]*: ", ""));
        } else if (error instanceof IllegalArgumentException && "电子书文件超过 64 MB。".equals(message)) {
            setStatus(message);
        } else {
            setStatus("操作没有完成。请检查文件、设备空间或本机设置后重试。");
        }
        Log.i("Bookgate", "operation failed type=" + error.getClass().getSimpleName()
                + " message=" + message);
    }

    private void setStatus(String value) {
        status[tab] = value;
        statusView.setText(value == null ? "" : value);
        statusView.setVisibility(value == null || value.trim().isEmpty() ? View.GONE : View.VISIBLE);
    }

    private void hideKeyboard() {
        View active = getCurrentFocus();
        if (active != null) {
            getSystemService(InputMethodManager.class).hideSoftInputFromWindow(active.getWindowToken(), 0);
            active.clearFocus();
        }
    }

    private static String readText(File file) throws IOException {
        try (FileInputStream input = new FileInputStream(file);
             ByteArrayOutputStream output = new ByteArrayOutputStream()) {
            byte[] buffer = new byte[8192];
            int n;
            while ((n = input.read(buffer)) >= 0) output.write(buffer, 0, n);
            return new String(output.toByteArray(), StandardCharsets.UTF_8);
        }
    }

    private LinearLayout column() {
        LinearLayout layout = new LinearLayout(this);
        layout.setOrientation(LinearLayout.VERTICAL);
        return layout;
    }

    private void heading(String value) {
        TextView text = label(value, 25, INK);
        text.setTypeface(Typeface.create("sans-serif", Typeface.BOLD));
        add(text, 5);
    }

    private void section(String value) {
        TextView text = label(value, 17, INK);
        text.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        add(text, 18);
    }

    private TextView label(String value, int size, int color) {
        TextView text = new TextView(this);
        text.setText(value);
        text.setTextSize(size);
        text.setTextColor(color);
        text.setLineSpacing(dp(2), 1.05f);
        return text;
    }

    private EditText field(String hint, String value, int min, int max) {
        EditText edit = new EditText(this);
        edit.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_MULTI_LINE);
        edit.setGravity(Gravity.TOP | Gravity.START);
        edit.setTextSize(16);
        edit.setMinLines(min);
        edit.setMaxLines(max);
        edit.setPadding(dp(12), dp(9), dp(12), dp(9));
        edit.setBackground(shape(WHITE, LINE));
        edit.setTextColor(INK);
        edit.setHintTextColor(SECONDARY);
        edit.setHint(hint);
        edit.setText(value);
        add(edit, 9);
        return edit;
    }

    private Button makeButton(String text, boolean primary) {
        Button button = new Button(this);
        button.setText(text);
        button.setAllCaps(false);
        button.setTextSize(14);
        button.setTextColor(primary ? Color.WHITE : GREEN);
        button.setBackgroundTintList(null);
        button.setBackground(new android.graphics.drawable.RippleDrawable(
                ColorStateList.valueOf(0x29496F5F), shape(primary ? GREEN : WHITE, primary ? GREEN : LINE), null));
        return button;
    }

    private void action(String text, boolean primary, Runnable callback) {
        Button button = makeButton(text, primary);
        button.setMinHeight(dp(47));
        add(button, 9);
        button.setOnClickListener(view -> {
            if (!busy) callback.run();
        });
    }

    private void add(View view, int margin) {
        LinearLayout.LayoutParams placement = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        placement.topMargin = dp(margin);
        page.addView(view, placement);
    }

    private GradientDrawable shape(int fill, int line) {
        GradientDrawable shape = new GradientDrawable();
        shape.setColor(fill);
        shape.setStroke(dp(1), line);
        shape.setCornerRadius(dp(8));
        return shape;
    }

    private int dp(int dp) {
        return (int) (getResources().getDisplayMetrics().density * dp + 0.5f);
    }
}
