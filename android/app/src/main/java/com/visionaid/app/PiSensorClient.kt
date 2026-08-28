package com.visionaid.app

import android.util.Log
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import org.json.JSONObject
import java.util.concurrent.TimeUnit

/**
 * PiSensorClient - connects to the Raspberry Pi obstacle-detection WebSocket
 * server running on port 8765.
 *
 * Pi sends:
 *   {
 *     "distance_mm": 850,
 *     "alerts": [{"label": "person", "position": "left", "confidence": 0.92}],
 *     "timestamp": 1234567890.0
 *   }
 *
 * We convert this to a TTS sentence and fire onAlert().
 */
class PiSensorClient(
    private val prefs: PrefsManager,
    private val onAlert: (String) -> Unit,
    private val onStatusChange: (Boolean) -> Unit,
) {
    private val TAG = "PiSensorClient"
    private var webSocket: WebSocket? = null
    private var isConnected = false

    private val client = OkHttpClient.Builder()
        .readTimeout(0, TimeUnit.MILLISECONDS)
        .pingInterval(20, TimeUnit.SECONDS)
        .connectTimeout(5, TimeUnit.SECONDS)
        .build()

    fun connect() {
        val url = "ws://${prefs.piIp}:8765"
        Log.d(TAG, "Connecting Pi sensor: $url")
        webSocket = client.newWebSocket(Request.Builder().url(url).build(), buildListener())
    }

    fun disconnect() {
        webSocket?.close(1000, "App closing")
        webSocket = null
        isConnected = false
    }

    val connected: Boolean get() = isConnected

    private fun buildListener() = object : WebSocketListener() {
        override fun onOpen(ws: WebSocket, response: Response) {
            Log.d(TAG, "Pi sensor connected")
            isConnected = true
            onStatusChange(true)
        }
        override fun onMessage(ws: WebSocket, text: String) {
            Log.d(TAG, "Pi alert: $text")
            try { parseAndDeliver(text) } catch (e: Exception) {
                Log.e(TAG, "Parse error: ${e.message}")
            }
        }
        override fun onClosing(ws: WebSocket, code: Int, reason: String) { ws.close(1000, null) }
        override fun onClosed(ws: WebSocket, code: Int, reason: String) {
            isConnected = false; onStatusChange(false); scheduleReconnect()
        }
        override fun onFailure(ws: WebSocket, t: Throwable, response: Response?) {
            Log.e(TAG, "Pi failure: ${t.message}")
            isConnected = false; onStatusChange(false); scheduleReconnect()
        }
    }

    /**
     * Parses Pi JSON and builds a natural TTS sentence.
     *
     * Handles BOTH alert formats:
     *   New: [{"label": "person", "position": "left", "confidence": 0.92}]
     *   Old: ["person on left"]  (backwards compat)
     *
     * Output: "Warning! Obstacle 85 centimetres away. Person on the left."
     */
    private fun parseAndDeliver(raw: String) {
        val json   = JSONObject(raw)
        val distMm = json.optInt("distance_mm", -1)
        val arr    = json.optJSONArray("alerts")

        val sb = StringBuilder("Warning! ")
        if (distMm > 0) sb.append("Obstacle ${distMm / 10} centimetres away. ")

        if (arr != null) {
            for (i in 0 until arr.length()) {
                val item = arr.get(i)
                when (item) {
                    is JSONObject -> {
                        // New format: {"label": "person", "position": "left", "confidence": 0.92}
                        val label    = item.optString("label", "object")
                        val position = item.optString("position", "")
                        val part = if (position.isNotBlank()) "$label on the $position" else label
                        sb.append(part.replaceFirstChar { it.uppercaseChar() }).append(". ")
                    }
                    is String -> {
                        // Old format: "person on left"
                        sb.append(item.replaceFirstChar { it.uppercaseChar() }).append(". ")
                    }
                    else -> { /* ignore */ }
                }
            }
        }

        val sentence = sb.toString().trim()
        if (sentence.length > "Warning!".length) onAlert(sentence)
    }

    private fun scheduleReconnect() {
        android.os.Handler(android.os.Looper.getMainLooper()).postDelayed({
            if (!isConnected) connect()
        }, 4000)
    }
}
