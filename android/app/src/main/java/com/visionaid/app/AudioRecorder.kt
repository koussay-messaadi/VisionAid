package com.visionaid.app

import android.Manifest
import android.content.Context
import android.content.pm.PackageManager
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.MediaRecorder
import android.util.Log
import androidx.core.content.ContextCompat
import java.io.ByteArrayOutputStream

/**
 * AudioRecorder — records from the microphone in PCM format and
 * packages the bytes as a WAV file for Whisper to transcribe.
 *
 * WAV is used because it's universally supported and requires no encoding.
 * The server's Whisper STT accepts WAV natively.
 */
class AudioRecorder(private val context: Context) {

    private val TAG = "AudioRecorder"

    private val SAMPLE_RATE    = 16000   // 16kHz — Whisper's native rate
    private val CHANNEL_CONFIG = AudioFormat.CHANNEL_IN_MONO
    private val AUDIO_FORMAT   = AudioFormat.ENCODING_PCM_16BIT

    private var audioRecord: AudioRecord? = null
    private var isRecording  = false
    private var pcmBuffer    = ByteArrayOutputStream()

    /**
     * Start recording. Call stop() to get the audio bytes.
     */
    fun start() {
        if (!hasPermission()) {
            Log.e(TAG, "RECORD_AUDIO permission not granted")
            return
        }
        val bufferSize = AudioRecord.getMinBufferSize(SAMPLE_RATE, CHANNEL_CONFIG, AUDIO_FORMAT)
        audioRecord = AudioRecord(
            MediaRecorder.AudioSource.MIC,
            SAMPLE_RATE, CHANNEL_CONFIG, AUDIO_FORMAT, bufferSize
        )
        pcmBuffer = ByteArrayOutputStream()
        isRecording = true
        audioRecord?.startRecording()

        Thread {
            val buffer = ByteArray(bufferSize)
            while (isRecording) {
                val bytesRead = audioRecord?.read(buffer, 0, buffer.size) ?: 0
                if (bytesRead > 0) {
                    pcmBuffer.write(buffer, 0, bytesRead)
                }
            }
        }.start()

        Log.d(TAG, "Recording started")
    }

    /**
     * Stop recording and return WAV-encoded bytes ready for Whisper.
     * Returns null if nothing was recorded.
     */
    fun stop(): ByteArray? {
        isRecording = false
        audioRecord?.stop()
        audioRecord?.release()
        audioRecord = null

        val pcmData = pcmBuffer.toByteArray()
        if (pcmData.isEmpty()) return null

        Log.d(TAG, "Stopped. PCM size: ${pcmData.size} bytes")
        return pcmToWav(pcmData)
    }

    // ── WAV header builder ────────────────────────────────────────────────────

    private fun pcmToWav(pcm: ByteArray): ByteArray {
        val out = ByteArrayOutputStream()

        val channels      = 1
        val bitsPerSample = 16
        val byteRate      = SAMPLE_RATE * channels * bitsPerSample / 8
        val blockAlign    = channels * bitsPerSample / 8
        val dataSize      = pcm.size
        val chunkSize     = 36 + dataSize

        // WAV is little-endian — write multi-byte values low-byte first
        fun writeInt(v: Int) {
            out.write(v and 0xFF)
            out.write((v shr 8) and 0xFF)
            out.write((v shr 16) and 0xFF)
            out.write((v shr 24) and 0xFF)
        }
        fun writeShort(v: Int) {
            out.write(v and 0xFF)
            out.write((v shr 8) and 0xFF)
        }

        // RIFF header
        out.write("RIFF".toByteArray())
        writeInt(chunkSize)
        out.write("WAVE".toByteArray())

        // fmt sub-chunk
        out.write("fmt ".toByteArray())
        writeInt(16)              // sub-chunk size
        writeShort(1)             // PCM = 1
        writeShort(channels)
        writeInt(SAMPLE_RATE)
        writeInt(byteRate)
        writeShort(blockAlign)
        writeShort(bitsPerSample)

        // data sub-chunk
        out.write("data".toByteArray())
        writeInt(dataSize)
        out.write(pcm)

        return out.toByteArray()
    }

    private fun hasPermission() =
        ContextCompat.checkSelfPermission(context, Manifest.permission.RECORD_AUDIO) ==
                PackageManager.PERMISSION_GRANTED
}
