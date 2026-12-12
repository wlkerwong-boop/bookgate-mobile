package org.bookgate.mobile;

import android.content.Context;
import android.content.SharedPreferences;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.util.Base64;

import java.nio.charset.StandardCharsets;
import java.security.KeyStore;

import javax.crypto.Cipher;
import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;

final class LocalKey {
    private static final String ALIAS = "bookgate-deepseek";
    private final SharedPreferences storage;

    LocalKey(Context context) {
        storage = context.getSharedPreferences("device-key", Context.MODE_PRIVATE);
    }

    boolean isSaved() {
        return storage.contains("ciphertext");
    }

    void save(String value) throws Exception {
        KeyStore keyStore = openKeyStore();
        if (value.isEmpty()) {
            if (!storage.edit().clear().commit()) {
                throw new IllegalStateException("Unable to clear key storage");
            }
            keyStore.deleteEntry(ALIAS);
            return;
        }
        if (!keyStore.containsAlias(ALIAS)) {
            KeyGenerator generator = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore");
            generator.init(new KeyGenParameterSpec.Builder(ALIAS,
                    KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT)
                    .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                    .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                    .build());
            generator.generateKey();
        }
        Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.ENCRYPT_MODE, keyStore.getKey(ALIAS, null));
        byte[] encrypted = cipher.doFinal(value.getBytes(StandardCharsets.UTF_8));
        if (!storage.edit()
                .putString("iv", Base64.encodeToString(cipher.getIV(), Base64.NO_WRAP))
                .putString("ciphertext", Base64.encodeToString(encrypted, Base64.NO_WRAP))
                .commit()) {
            throw new IllegalStateException("Unable to save key");
        }
    }

    String read() throws Exception {
        if (!isSaved()) {
            return "";
        }
        SecretKey key = (SecretKey) openKeyStore().getKey(ALIAS, null);
        Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        byte[] iv = Base64.decode(storage.getString("iv", ""), Base64.NO_WRAP);
        byte[] encrypted = Base64.decode(storage.getString("ciphertext", ""), Base64.NO_WRAP);
        cipher.init(Cipher.DECRYPT_MODE, key, new GCMParameterSpec(128, iv));
        return new String(cipher.doFinal(encrypted), StandardCharsets.UTF_8);
    }

    private static KeyStore openKeyStore() throws Exception {
        KeyStore keyStore = KeyStore.getInstance("AndroidKeyStore");
        keyStore.load(null);
        return keyStore;
    }
}
