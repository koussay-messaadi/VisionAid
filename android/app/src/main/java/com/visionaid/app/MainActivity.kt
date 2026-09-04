package com.visionaid.app

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Bundle
import android.os.VibrationEffect
import android.os.Vibrator
import android.speech.tts.TextToSpeech
import android.util.Log
import android.view.WindowManager
import android.widget.Toast
import androidx.appcompat.app.AppCompatActivity
import androidx.core.app.ActivityCompat
import androidx.core.content.ContextCompat
import androidx.lifecycle.lifecycleScope
import com.visionaid.app.databinding.ActivityMainBinding
import kotlinx.coroutines.launch
import java.util.Locale

class MainActivity : AppCompatActivity() {

    private lateinit var binding: ActivityMainBinding
    private lateinit var apiClient: ApiClient
    private lateinit var audioRecorder: AudioRecorder
    private lateinit var audioPlayer: AudioPlayer
    private lateinit var locationProvider: LocationProvider
    private lateinit var cameraCapture: CameraCapture
    private lateinit var actionHandler: ActionHandler
    private lateinit var piSensorClient: PiSensorClient
    private lateinit var tts: TextToSpeech

    private var isRecording = false
    private var isConnected = false
    private var piStreamVisible = false
    private lateinit var mjpegDecoder: MjpegDecoder
    private var isTtsReady = false

    companion object {
        private const val TAG = "VisionAid"
        private val REQUIRED_PERMISSIONS = arrayOf(
            Manifest.permission.RECORD_AUDIO,
            Manifest.permission.ACCESS_FINE_LOCATION,
            Manifest.permission.CAMERA,
            Manifest.permission.CALL_PHONE,
            Manifest.permission.SEND_SMS,
        )
        private const val PERMISSION_REQUEST_CODE = 100
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        binding = ActivityMainBinding.inflate(layoutInflater)
        setContentView(binding.root)

        // Keep screen on — user is blind, shouldn't time out mid-interaction
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)

        // Init all components
        audioRecorder = AudioRecorder(this)
        audioPlayer   = AudioPlayer(this)
        locationProvider = LocationProvider(this)
        cameraCapture = CameraCapture(this)
        actionHandler = ActionHandler(this)
        val prefs = PrefsManager(this)
        apiClient     = ApiClient(prefs = prefs, listener = buildWsListener())

        // Init TTS
        tts = TextToSpeech(this) { status ->
            if (status == TextToSpeech.SUCCESS) {
                tts.language = Locale.US
                isTtsReady = true
            }
        }

        // Init Pi Sensor
        piSensorClient = PiSensorClient(
            prefs = prefs,
            onAlert = { text -> runOnUiThread { speak(text) } },
            onStatusChange = { connected ->
                Log.d(TAG, "Pi Sensor connected: $connected")
            }
        )

        // Init MJPEG decoder for Pi live stream
        mjpegDecoder = MjpegDecoder(
            url = "http://${prefs.piIp}:5000/video_feed",
            onFrame = { bmp ->
                binding.ivPiFeed.setImageBitmap(bmp)
                binding.tvStreamLoading.visibility = android.view.View.GONE
            },
            onError = { msg ->
                binding.tvStreamLoading.text = "⚠️ Stream error: $msg"
                binding.tvStreamLoading.visibility = android.view.View.VISIBLE
            }
        )

        setupUI()

        // Request permissions on first launch
        if (!allPermissionsGranted()) {
            ActivityCompat.requestPermissions(this, REQUIRED_PERMISSIONS, PERMISSION_REQUEST_CODE)
        } else {
            connectToServer()
        }
    }

    private fun setupUI() {
        // Big tap button — entire screen is also tappable for blind users
        binding.btnMic.setOnClickListener { toggleRecording() }
        binding.root.setOnClickListener { toggleRecording() }

        // Long press → take photo and describe scene
        binding.btnMic.setOnLongClickListener {
            describeScene()
            true
        }

        // Settings icon in top-right corner
        binding.btnSettings.setOnClickListener {
            startActivity(Intent(this, SettingsActivity::class.java))
        }

        binding.btnCamera.setOnClickListener { togglePiStream() }
        binding.streamContainer.setOnClickListener { describeSceneFromPi() }
        setUiState(UiState.IDLE)
    }

    private fun connectToServer() {
        updateStatusText("Connecting…")
        apiClient.connect()
    }

    private fun toggleRecording() {
        if (!isConnected) {
            vibrate(longArrayOf(0, 100, 100, 100))
            updateStatusText("Not connected. Check server IP in Settings.")
            return
        }
        if (isRecording) stopRecording() else startRecording()
    }

    private fun startRecording() {
        isRecording = true
        setUiState(UiState.RECORDING)
        vibrate(longArrayOf(0, 80))  // 1 short buzz = "I'm listening"
        audioRecorder.start()
    }

    private fun stopRecording() {
        isRecording = false
        setUiState(UiState.PROCESSING)
        vibrate(longArrayOf(0, 40, 60, 40))  // 2 light taps = "processing"
        val audioBytes = audioRecorder.stop()
        if (audioBytes == null || audioBytes.isEmpty()) {
            setUiState(UiState.IDLE)
            return
        }
        val location = locationProvider.getLastLocation()
        lifecycleScope.launch {
            apiClient.sendAudio(audioBytes, location?.latitude ?: 0.0, location?.longitude ?: 0.0)
        }
    }

    private fun describeScene() {
        if (!isConnected) return
        setUiState(UiState.PROCESSING)
        vibrate(longArrayOf(0, 200))
        lifecycleScope.launch {
            val imageB64 = cameraCapture.captureBase64()
            val location = locationProvider.getLastLocation()
            apiClient.sendImage(imageB64, location?.latitude ?: 0.0, location?.longitude ?: 0.0)
        }
    }



    // -- Pi Camera Stream ---------------------------------------------------------

    private fun togglePiStream() {
        piStreamVisible = !piStreamVisible
        if (piStreamVisible) {
            binding.streamContainer.visibility = android.view.View.VISIBLE
            binding.streamContainer.alpha = 0f
            binding.streamContainer.animate().alpha(1f).setDuration(250).start()
            binding.tvStreamLoading.visibility = android.view.View.VISIBLE
            binding.btnCamera.setColorFilter(android.graphics.Color.WHITE)
            mjpegDecoder.start(lifecycleScope)
        } else {
            binding.streamContainer.animate().alpha(0f).setDuration(200)
                .withEndAction {
                    binding.streamContainer.visibility = android.view.View.GONE
                }.start()
            binding.btnCamera.clearColorFilter()
            mjpegDecoder.stop()
        }
    }

    private fun describeSceneFromPi() {
        if (!isConnected) return
        setUiState(UiState.PROCESSING)
        vibrate(longArrayOf(0, 200))
        val piIp = PrefsManager(this).piIp
        lifecycleScope.launch {
            val b64 = kotlinx.coroutines.withContext(kotlinx.coroutines.Dispatchers.IO) {
                try {
                    val conn = java.net.URL("http://$piIp:5000/snapshot").openConnection()
                        as java.net.HttpURLConnection
                    conn.connectTimeout = 3000; conn.readTimeout = 5000; conn.connect()
                    val bytes = conn.inputStream.readBytes(); conn.disconnect()
                    android.util.Base64.encodeToString(bytes, android.util.Base64.NO_WRAP)
                } catch (e: Exception) {
                    Log.e(TAG, "Snapshot failed: ${e.message}")
                    null
                }
            }
            if (b64 != null) {
                val loc = locationProvider.getLastLocation()
                apiClient.sendImage(b64, loc?.latitude ?: 0.0, loc?.longitude ?: 0.0)
            } else {
                runOnUiThread {
                    setUiState(UiState.IDLE)
                    speak("Could not reach the Pi camera. Make sure the Raspberry Pi is on and connected.")
                    Toast.makeText(this@MainActivity, "Snapshot failed — check Pi IP in Settings", Toast.LENGTH_LONG).show()
                }
            }
        }
    }

    // ── WebSocket Listener callbacks ─────────────────────────────────────────

    private fun buildWsListener() = object : ApiClient.WsListener {

        override fun onConnected() {
            isConnected = true
            runOnUiThread {
                setUiState(UiState.IDLE)
                updateStatusText("Ready")
                vibrate(longArrayOf(0, 60, 60, 60))  // 3 quick buzzes = connected
            }
        }

        override fun onDisconnected() {
            isConnected = false
            runOnUiThread {
                setUiState(UiState.DISCONNECTED)
                updateStatusText("Disconnected — retrying…")
            }
            // Auto-reconnect after 3 seconds
            android.os.Handler(mainLooper).postDelayed({ apiClient.connect() }, 3000)
        }

        override fun onTranscript(text: String) {
            runOnUiThread { binding.tvTranscript.text = "You: $text" }
        }

        override fun onResponse(text: String) {
            runOnUiThread { binding.tvResponse.text = text }
        }

        override fun onAudio(mp3Bytes: ByteArray) {
            runOnUiThread { setUiState(UiState.SPEAKING) }
            audioPlayer.play(mp3Bytes) {
                runOnUiThread {
                    setUiState(UiState.IDLE)
                    vibrate(longArrayOf(0, 50, 50, 50))  // done
                }
            }
        }

        override fun onCallAction(phone: String, name: String) {
            runOnUiThread { actionHandler.makeCall(phone, name) }
        }

        override fun onSmsAction(phone: String, message: String) {
            runOnUiThread { actionHandler.sendSms(phone, message) }
        }

        override fun onError(message: String) {
            Log.e(TAG, "WS error: $message")
            runOnUiThread {
                setUiState(UiState.IDLE)
                Toast.makeText(this@MainActivity, "Error: $message", Toast.LENGTH_SHORT).show()
            }
        }
    }

    // ── UI State ─────────────────────────────────────────────────────────────

    enum class UiState { IDLE, RECORDING, PROCESSING, SPEAKING, DISCONNECTED }

    private fun setUiState(state: UiState) {
        when (state) {
            UiState.IDLE         -> {
                binding.btnMic.setImageResource(android.R.drawable.ic_btn_speak_now)
                binding.tvStatus.text = "Tap to speak"
                binding.viewPulse.clearAnimation()
            }
            UiState.RECORDING    -> {
                binding.tvStatus.text = "Listening…"
                binding.viewPulse.startAnimation(
                    android.view.animation.AnimationUtils.loadAnimation(this, android.R.anim.fade_in)
                )
            }
            UiState.PROCESSING   -> {
                binding.tvStatus.text = "Processing…"
            }
            UiState.SPEAKING     -> {
                binding.tvStatus.text = "Speaking…"
            }
            UiState.DISCONNECTED -> {
                binding.tvStatus.text = "Disconnected"
            }
        }
    }

    private fun updateStatusText(text: String) {
        runOnUiThread { binding.tvStatus.text = text }
    }

    /**
     * Speak text via TTS. Uses QUEUE_FLUSH so Pi obstacle alerts always
     * interrupt whatever is currently being said — safety critical!
     */
    private fun speak(text: String) {
        if (isTtsReady) {
            tts.speak(text, TextToSpeech.QUEUE_FLUSH, null, null)
            Log.d(TAG, "TTS: $text")
        }
    }

    // ── Vibration helper ─────────────────────────────────────────────────────

    private fun vibrate(pattern: LongArray) {
        val vibrator = getSystemService(Vibrator::class.java)
        vibrator?.vibrate(VibrationEffect.createWaveform(pattern, -1))
    }

    // ── Permissions ──────────────────────────────────────────────────────────

    private fun allPermissionsGranted() = REQUIRED_PERMISSIONS.all {
        ContextCompat.checkSelfPermission(this, it) == PackageManager.PERMISSION_GRANTED
    }

    override fun onRequestPermissionsResult(
        requestCode: Int, permissions: Array<String>, grantResults: IntArray
    ) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        if (requestCode == PERMISSION_REQUEST_CODE && grantResults.isNotEmpty()) {
            connectToServer()
        }
    }

    override fun onResume() {
        super.onResume()
        locationProvider.start()
        if (!isConnected) connectToServer()
        piSensorClient.connect()
    }

    override fun onPause() {
        super.onPause()
        locationProvider.stop()
        if (isRecording) stopRecording()
        piSensorClient.disconnect()
    }

    override fun onDestroy() {
        super.onDestroy()
        apiClient.disconnect()
        piSensorClient.disconnect()
        mjpegDecoder.stop()
        tts.stop()
        tts.shutdown()
        audioPlayer.release()
    }
}
