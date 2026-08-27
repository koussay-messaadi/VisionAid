package com.visionaid.app

import android.content.Context
import android.media.AudioAttributes
import android.media.MediaPlayer
import android.util.Log
import java.io.File
import java.io.FileOutputStream

/**
 * AudioPlayer — plays MP3 bytes received from the TTS server.
 *
 * The server sends raw MP3 bytes (base64-decoded). We write them to a temp
 * file and play with MediaPlayer — simplest & most reliable approach on Android.
 */
class AudioPlayer(private val context: Context) {

    private val TAG = "AudioPlayer"
    private var mediaPlayer: MediaPlayer? = null

    /**
     * Play MP3 bytes. Calls [onFinished] when playback completes.
     */
    fun play(mp3Bytes: ByteArray, onFinished: () -> Unit) {
        if (mp3Bytes.isEmpty()) {
            onFinished()
            return
        }

        try {
            // Write bytes to a temp file
            val tmpFile = File.createTempFile("va_audio_", ".mp3", context.cacheDir)
            FileOutputStream(tmpFile).use { it.write(mp3Bytes) }

            // Release any previous player
            release()

            mediaPlayer = MediaPlayer().apply {
                setAudioAttributes(
                    AudioAttributes.Builder()
                        .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH)
                        .setUsage(AudioAttributes.USAGE_ASSISTANCE_ACCESSIBILITY)
                        .build()
                )
                setDataSource(tmpFile.absolutePath)
                prepare()

                setOnCompletionListener {
                    tmpFile.delete()
                    release()
                    mediaPlayer = null
                    onFinished()
                }

                setOnErrorListener { _, what, extra ->
                    Log.e(TAG, "MediaPlayer error: what=$what extra=$extra")
                    tmpFile.delete()
                    onFinished()
                    true
                }

                start()
            }
            Log.d(TAG, "Playing ${mp3Bytes.size} bytes of MP3")

        } catch (e: Exception) {
            Log.e(TAG, "Failed to play audio: ${e.message}")
            onFinished()
        }
    }

    fun release() {
        mediaPlayer?.release()
        mediaPlayer = null
    }
}
