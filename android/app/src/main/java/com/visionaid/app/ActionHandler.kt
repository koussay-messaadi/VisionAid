package com.visionaid.app

import android.Manifest
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.telephony.SmsManager
import android.util.Log
import androidx.core.content.ContextCompat

/**
 * ActionHandler — executes native Android actions triggered by the agent.
 *
 * The backend agent sends CALL_ACTION and SMS_ACTION signals when the user
 * asks to call or text someone. This class intercepts those and fires the
 * real Android intents to actually make the call / send the SMS.
 */
class ActionHandler(private val context: Context) {

    private val TAG = "ActionHandler"

    /**
     * Dial [phone] immediately (no user confirmation — the agent already confirmed verbally).
     * Requires CALL_PHONE permission.
     */
    fun makeCall(phone: String, name: String) {
        Log.d(TAG, "Initiating call to $name ($phone)")

        val cleanPhone = phone.replace(" ", "")

        if (ContextCompat.checkSelfPermission(context, Manifest.permission.CALL_PHONE)
            == PackageManager.PERMISSION_GRANTED) {
            // ACTION_CALL dials immediately without user interaction
            val intent = Intent(Intent.ACTION_CALL, Uri.parse("tel:$cleanPhone")).apply {
                flags = Intent.FLAG_ACTIVITY_NEW_TASK
            }
            context.startActivity(intent)
        } else {
            // Fallback: open dialer so user can confirm
            Log.w(TAG, "CALL_PHONE permission denied — opening dialer instead")
            val intent = Intent(Intent.ACTION_DIAL, Uri.parse("tel:$cleanPhone")).apply {
                flags = Intent.FLAG_ACTIVITY_NEW_TASK
            }
            context.startActivity(intent)
        }
    }

    /**
     * Send an SMS to [phone] with [message].
     * Requires SEND_SMS permission.
     */
    fun sendSms(phone: String, message: String) {
        Log.d(TAG, "Sending SMS to $phone: $message")

        val cleanPhone = phone.replace(" ", "")

        if (ContextCompat.checkSelfPermission(context, Manifest.permission.SEND_SMS)
            == PackageManager.PERMISSION_GRANTED) {
            try {
                @Suppress("DEPRECATION")
                val smsManager = SmsManager.getDefault()
                smsManager.sendTextMessage(cleanPhone, null, message, null, null)
                Log.d(TAG, "SMS sent successfully")
            } catch (e: Exception) {
                Log.e(TAG, "Failed to send SMS: ${e.message}")
            }
        } else {
            Log.w(TAG, "SEND_SMS permission denied")
        }
    }
}
