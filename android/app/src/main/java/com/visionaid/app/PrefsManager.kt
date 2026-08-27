package com.visionaid.app

import android.content.Context

/**
 * PrefsManager — stores user configuration in SharedPreferences.
 *
 * ────────────────────────────────────────────────────────────────
 * ⚠️  IMPORTANT: Set your PC's local IP address here or in Settings!
 * To find your PC's IP on Windows:
 *   1. Open Command Prompt
 *   2. Type: ipconfig
 *   3. Look for "IPv4 Address" under your Wi-Fi adapter
 *   Example: 192.168.1.45
 * ────────────────────────────────────────────────────────────────
 */
class PrefsManager(context: Context) {

    private val prefs = context.getSharedPreferences("visionaid_prefs", Context.MODE_PRIVATE)

    companion object {
        private const val KEY_SERVER_IP   = "server_ip"
        private const val KEY_USER_NAME   = "user_name"
        private const val KEY_LANGUAGE    = "language"

        // ⬇️  SET YOUR PC'S LOCAL IP HERE (find it with `ipconfig` in cmd)
        const val DEFAULT_SERVER_IP = "192.168.1.100"
    }

    var serverIp: String
        get() = prefs.getString(KEY_SERVER_IP, DEFAULT_SERVER_IP) ?: DEFAULT_SERVER_IP
        set(value) = prefs.edit().putString(KEY_SERVER_IP, value).apply()

    var userName: String
        get() = prefs.getString(KEY_USER_NAME, "User") ?: "User"
        set(value) = prefs.edit().putString(KEY_USER_NAME, value).apply()

    var language: String
        get() = prefs.getString(KEY_LANGUAGE, "en") ?: "en"
        set(value) = prefs.edit().putString(KEY_LANGUAGE, value).apply()

    var piIp: String
        get() = prefs.getString("pi_ip", DEFAULT_SERVER_IP) ?: DEFAULT_SERVER_IP
        set(value) = prefs.edit().putString("pi_ip", value).apply()
}
