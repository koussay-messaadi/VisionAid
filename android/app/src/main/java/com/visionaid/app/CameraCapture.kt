package com.visionaid.app

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.util.Base64
import android.util.Log
import androidx.camera.core.*
import androidx.camera.lifecycle.ProcessCameraProvider
import androidx.core.content.ContextCompat
import androidx.lifecycle.LifecycleOwner
import kotlinx.coroutines.suspendCancellableCoroutine
import java.io.ByteArrayOutputStream
import java.util.concurrent.Executors
import kotlin.coroutines.resume
import kotlin.coroutines.resumeWithException

/**
 * CameraCapture — takes a single JPEG photo and returns it as a base64 string.
 * The server's describe_scene tool receives this and sends it to Groq's vision model.
 */
class CameraCapture(private val context: Context) {

    private val TAG = "CameraCapture"
    private val executor = Executors.newSingleThreadExecutor()

    /**
     * Capture a photo and return it as base64 JPEG string.
     * Returns null if camera unavailable or capture fails.
     */
    suspend fun captureBase64(): String? = suspendCancellableCoroutine { cont ->
        val cameraProviderFuture = ProcessCameraProvider.getInstance(context)

        cameraProviderFuture.addListener({
            try {
                val cameraProvider = cameraProviderFuture.get()

                val imageCapture = ImageCapture.Builder()
                    .setCaptureMode(ImageCapture.CAPTURE_MODE_MINIMIZE_LATENCY)
                    .build()

                val cameraSelector = CameraSelector.DEFAULT_BACK_CAMERA

                cameraProvider.unbindAll()

                if (context is LifecycleOwner) {
                    cameraProvider.bindToLifecycle(context, cameraSelector, imageCapture)
                }

                imageCapture.takePicture(
                    executor,
                    object : ImageCapture.OnImageCapturedCallback() {
                        override fun onCaptureSuccess(image: ImageProxy) {
                            try {
                                val b64 = imageProxyToBase64(image)
                                image.close()
                                Log.d(TAG, "Captured image, b64 length: ${b64?.length}")
                                cont.resume(b64)
                            } catch (e: Exception) {
                                image.close()
                                cont.resume(null)
                            }
                        }

                        override fun onError(exception: ImageCaptureException) {
                            Log.e(TAG, "Capture failed: ${exception.message}")
                            cont.resume(null)
                        }
                    }
                )
            } catch (e: Exception) {
                Log.e(TAG, "Camera setup failed: ${e.message}")
                cont.resume(null)
            }
        }, ContextCompat.getMainExecutor(context))
    }

    private fun imageProxyToBase64(image: ImageProxy): String? {
        val buffer = image.planes[0].buffer
        val bytes  = ByteArray(buffer.remaining())
        buffer.get(bytes)

        // Compress to JPEG at 80% quality to reduce payload size
        val bitmap = BitmapFactory.decodeByteArray(bytes, 0, bytes.size) ?: return null
        val out    = ByteArrayOutputStream()
        bitmap.compress(Bitmap.CompressFormat.JPEG, 80, out)

        return Base64.encodeToString(out.toByteArray(), Base64.NO_WRAP)
    }
}
