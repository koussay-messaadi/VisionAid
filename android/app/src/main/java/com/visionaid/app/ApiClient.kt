package com.visionaid.app

import android.util.Base64
import android.util.Log
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.*
import org.json.JSONObject
import java.util.concurrent.TimeUnit

/**
 * ApiClient — manages the WebSocket connection to the VisionAid FastAPI backend.
 *
 * Server URL format:  ws://192.168.x.x:8000/ws
 * ─────────────────────────────────────────────
 * Set your PC's local IP in Settings → the app stores it in SharedPreferences.
 */
class ApiClient(
    private val prefs: PrefsManager,
    private val listener: WsListener,
) {
    interface WsListener {
        fun onConnected()
        fun onDisconnected()
        fun onTranscript(text: String)
        fun onResponse(text: String)
        fun onAudio(mp3Bytes: ByteArray)
        fun onCallAction(phone: String, name: String)
        fun onSmsAction(phone: String, message: String)
        fun onError(message: String)
    }

    private val TAG = "ApiClient"
    private var webSocket: WebSocket? = null
    private var sessionId: String = java.util.UUID.randomUUID().toString()

    private val client = OkHttpClient.Builder()
        .readTimeout(0, TimeUnit.MILLISECONDS)   // WebSocket needs unlimited read
        .pingInterval(20, TimeUnit.SECONDS)
        .build()

    // ── Connect ──────────────────────────────────────────────────────────────

    fun connect() {
        val serverIp = prefs.serverIp
        val url = "ws://$serverIp:8000/ws"
        Log.d(TAG, "Connecting to $url")

        val request = Request.Builder().url(url).build()
        webSocket = client.newWebSocket(request, buildWsListener())
    }

    fun disconnect() {
        webSocket?.close(1000, "App closing")
        webSocket = null
    }

    // ── Send audio (base64 WAV/PCM bytes) ────────────────────────────────────

    suspend fun sendAudio(audioBytes: ByteArray, lat: Double, lng: Double) {
        withContext(Dispatchers.IO) {
            val b64 = Base64.encodeToString(audioBytes, Base64.NO_WRAP)
            val msg = JSONObject().apply {
                put("type", "audio")
                put("data", b64)
                put("session_id", sessionId)
                put("lat", lat)
                put("lng", lng)
            }
            webSocket?.send(msg.toString())
        }
    }

    // ── Send image (base64 JPEG) ──────────────────────────────────────────────

    suspend fun sendImage(imageB64: String?, lat: Double, lng: Double) {
        withContext(Dispatchers.IO) {
            val msg = JSONObject().apply {
                put("type", "image")
                put("data", imageB64 ?: "")
                put("mode", "scene")
                put("lat", lat)
                put("lng", lng)
                put("session_id", sessionId)
            }
            webSocket?.send(msg.toString())
        }
    }

    // ── Send text (for testing) ───────────────────────────────────────────────

    suspend fun sendText(text: String, lat: Double = 0.0, lng: Double = 0.0) {
        withContext(Dispatchers.IO) {
            val msg = JSONObject().apply {
                put("type", "text")
                put("data", text)
                put("session_id", sessionId)
                put("lat", lat)
                put("lng", lng)
            }
            webSocket?.send(msg.toString())
        }
    }

    // ── OkHttp WebSocket listener ─────────────────────────────────────────────

    private fun buildWsListener() = object : WebSocketListener() {

        override fun onOpen(ws: WebSocket, response: Response) {
            Log.d(TAG, "WebSocket connected")
            listener.onConnected()
        }

        override fun onMessage(ws: WebSocket, text: String) {
            try {
                val json = JSONObject(text)
                when (json.getString("type")) {
                    "transcript" -> listener.onTranscript(json.getString("data"))
                    "response"   -> listener.onResponse(json.getString("data"))
                    "audio"      -> {
                        val bytes = Base64.decode(json.getString("data"), Base64.DEFAULT)
                        listener.onAudio(bytes)
                    }
                    "action"     -> handleAction(json)
                    "error"      -> listener.onError(json.optString("message", "Unknown error"))
                    "pong"       -> { /* heartbeat — ignore */ }
                }
            } catch (e: Exception) {
                Log.e(TAG, "Failed to parse message: ${e.message}")
            }
        }

        override fun onClosing(ws: WebSocket, code: Int, reason: String) {
            ws.close(1000, null)
        }

        override fun onClosed(ws: WebSocket, code: Int, reason: String) {
            Log.d(TAG, "WebSocket closed: $reason")
            listener.onDisconnected()
        }

        override fun onFailure(ws: WebSocket, t: Throwable, response: Response?) {
            Log.e(TAG, "WebSocket failure: ${t.message}")
            listener.onDisconnected()
        }
    }

    // ── Action parsing ────────────────────────────────────────────────────────

    private fun handleAction(json: JSONObject) {
        when (json.optString("action")) {
            "CALL" -> {
                val phone = json.optString("phone", "")
                val name  = json.optString("name", "")
                if (phone.isNotBlank()) listener.onCallAction(phone, name)
            }
            "SMS" -> {
                val phone   = json.optString("phone", "")
                val message = json.optString("message", "")
                if (phone.isNotBlank()) listener.onSmsAction(phone, message)
            }
        }
    }
}
