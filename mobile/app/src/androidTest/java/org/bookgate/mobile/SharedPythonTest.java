package org.bookgate.mobile;

import static org.junit.Assert.assertEquals;

import android.content.Context;
import androidx.test.ext.junit.runners.AndroidJUnit4;
import androidx.test.platform.app.InstrumentationRegistry;
import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;
import java.io.File;
import java.io.FileOutputStream;
import java.nio.charset.StandardCharsets;
import org.json.JSONObject;
import org.junit.Test;
import org.junit.runner.RunWith;

@RunWith(AndroidJUnit4.class)
public class SharedPythonTest {
    @Test
    public void importsFromInstalledApp() throws Exception {
        Context context = InstrumentationRegistry.getInstrumentation().getTargetContext();
        if (!Python.isStarted()) {
            Python.start(new AndroidPlatform(context));
        }
        Python python = Python.getInstance();
        python.getModule("bookgate");
        // These two imports are deferred until the corresponding feature runs.
        python.getModule("bookgate.feynman");
        python.getModule("bookgate.skillpack");

        File book = File.createTempFile("smoke", ".txt", context.getCacheDir());
        try {
            try (FileOutputStream output = new FileOutputStream(book)) {
                output.write("第一章\n测试正文。".getBytes(StandardCharsets.UTF_8));
            }
            String result = python.getModule("mobile_core").callAttr("reader_import",
                    book.getAbsolutePath(), book.getParent(), book.getName()).toString();
            JSONObject chapter = new JSONObject(result).getJSONArray("chapters").getJSONObject(0);
            assertEquals("测试正文。", chapter.getJSONArray("blocks").getString(0));
        } finally {
            book.delete();
        }
    }
}
