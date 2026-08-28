package com.visionaid.app

import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.util.Log
import kotlinx.coroutines.*
import okhttp3.OkHttpClient
import okhttp3.Request
import java.util.concurrent.TimeUnit

class MjpegDecoder(
    private val url: String,
    private val onFrame: (Bitmap) -> Unit,
    private val onError: (String) -> Unit,
) {
    companion object { private const val TAG = "MjpegDecoder" }
    private var job: Job? = null

    private val client = OkHttpClient.Builder()
        .connectTimeout(5, TimeUnit.SECONDS)
        .readTimeout(0, TimeUnit.MILLISECONDS)
        .build()

    fun start(scope: CoroutineScope) {
        job?.cancel()
        job = scope.launch(Dispatchers.IO) {
            try {
                val rsp = client.newCall(Request.Builder().url(url).build()).execute()
                if (!rsp.isSuccessful) {
                    withContext(Dispatchers.Main) { onError("HTTP ${rsp.code}") }
                    return@launch
                }
                val input = rsp.body?.byteStream()?.buffered() ?: return@launch

                // Scan raw bytes for JPEG SOI (0xFF 0xD8) and EOI (0xFF 0xD9) markers.
                // The Pi's Flask stream never sends Content-Length, so we detect frames
                // by their JPEG byte markers — works with any MJPEG server.
                val buf = java.io.ByteArrayOutputStream()
                var inJpeg = false
                var prev = -1

                while (isActive) {
                    val b = input.read()
                    if (b == -1) break

                    if (!inJpeg) {
                        // Waiting for JPEG SOI marker: 0xFF 0xD8
                        if (prev == 0xFF && b == 0xD8) {
                            inJpeg = true
                            buf.reset()
                            buf.write(0xFF)
                            buf.write(0xD8)
                        }
                    } else {
                        buf.write(b)
                        // Detect JPEG EOI marker: 0xFF 0xD9
                        if (prev == 0xFF && b == 0xD9) {
                            val jpegBytes = buf.toByteArray()
                            val bmp = BitmapFactory.decodeByteArray(jpegBytes, 0, jpegBytes.size)
                            if (bmp != null) {
                                withContext(Dispatchers.Main) { onFrame(bmp) }
                            }
                            inJpeg = false
                            buf.reset()
                        }
                    }
                    prev = b
                }
                rsp.close()
            } catch (e: CancellationException) {
                Log.d(TAG, "Stream cancelled")
            } catch (e: Exception) {
                Log.e(TAG, "Stream error: ${e.message}")
                withContext(Dispatchers.Main) { onError(e.message ?: "Stream error") }
            }
        }
    }

    fun stop() { job?.cancel(); job = null }
}
