package com.visionaid.app

import android.os.Bundle
import android.widget.Toast
import androidx.appcompat.app.AppCompatActivity
import com.visionaid.app.databinding.ActivitySettingsBinding

/**
 * SettingsActivity — lets the user change the server IP, user name, and language.
 * Access via the gear icon on the main screen.
 */
class SettingsActivity : AppCompatActivity() {

    private lateinit var binding: ActivitySettingsBinding
    private lateinit var prefs: PrefsManager

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        binding = ActivitySettingsBinding.inflate(layoutInflater)
        setContentView(binding.root)

        prefs = PrefsManager(this)

        // Pre-fill current values
        binding.etServerIp.setText(prefs.serverIp)
        binding.etPiIp.setText(prefs.piIp)
        binding.etUserName.setText(prefs.userName)
        binding.etLanguage.setText(prefs.language)

        binding.btnSave.setOnClickListener {
            val ip     = binding.etServerIp.text.toString().trim()
            val piIp   = binding.etPiIp.text.toString().trim()
            val name   = binding.etUserName.text.toString().trim()
            val lang   = binding.etLanguage.text.toString().trim()

            if (ip.isEmpty()) {
                Toast.makeText(this, "Server IP cannot be empty", Toast.LENGTH_SHORT).show()
                return@setOnClickListener
            }

            prefs.serverIp  = ip
            prefs.piIp      = piIp.ifEmpty { ip }  // default Pi IP = server IP if left blank
            prefs.userName  = name.ifEmpty { "User" }
            prefs.language  = lang.ifEmpty { "en" }

            Toast.makeText(this, "Settings saved. Reconnecting…", Toast.LENGTH_SHORT).show()
            finish()
        }

        binding.btnBack.setOnClickListener { finish() }

        // Help text
        binding.tvHint.text = """
            Server IP: IP of the PC running the AI backend (port 8000).
            Pi IP: IP of the Raspberry Pi running the obstacle sensor (port 8765).
            Both are on the same Wi-Fi — find each IP with 'ip a' (Pi) or 'ipconfig' (PC).
            
            Language: 'en' for English, 'fr' for French, 'ar' for Arabic.
        """.trimIndent()
    }
}
