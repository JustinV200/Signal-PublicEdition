// The voice bridge screen, opened from the console page's Voice tab (or ConsoleActivity's
// native screens): shows the bridge state in words, starts and stops the service, saves
// the pasted audiohub link and asks for the battery-optimisation exemption.
package io.github.justinv200.glasses.ui

import android.app.Activity
import android.os.Bundle
import android.widget.Button
import android.widget.EditText
import android.widget.TextView
import io.github.justinv200.glasses.R
import io.github.justinv200.glasses.pairing.PairingLink
import io.github.justinv200.glasses.pairing.PairingStore
import io.github.justinv200.glasses.service.BridgeService
import io.github.justinv200.glasses.service.BridgeSnapshot
import io.github.justinv200.glasses.service.BridgeStatus

/** Start/Stop, status, pairing and battery settings. */
class BridgeActivity : Activity() {
    private lateinit var pairingStore: PairingStore
    private lateinit var connectionText: TextView
    private lateinit var hubStatusText: TextView
    private lateinit var hubDetailText: TextView
    private lateinit var routeText: TextView
    private lateinit var messageText: TextView
    private lateinit var pairingText: TextView
    private lateinit var batteryText: TextView
    private lateinit var linkInput: EditText
    private lateinit var toggle: Button
    private var isRunning = false
    private val render: (BridgeSnapshot) -> Unit = ::showSnapshot

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_bridge)
        pairingStore = PairingStore(this)
        connectionText = findViewById(R.id.connection)
        hubStatusText = findViewById(R.id.hub_status)
        hubDetailText = findViewById(R.id.hub_detail)
        routeText = findViewById(R.id.route)
        messageText = findViewById(R.id.message)
        pairingText = findViewById(R.id.pairing)
        batteryText = findViewById(R.id.battery)
        linkInput = findViewById(R.id.link_input)
        toggle = findViewById(R.id.toggle)
        toggle.setOnClickListener { onToggle() }
        findViewById<Button>(R.id.save_link).setOnClickListener { saveLink() }
        findViewById<Button>(R.id.battery_button).setOnClickListener { requestBatteryExemption(this) }
    }

    override fun onStart() {
        super.onStart()
        BridgeStatus.addListener(render)
        showPairing()
    }

    override fun onResume() {
        super.onResume()
        // The owner may be back from the battery settings screen.
        batteryText.text = batteryStatusText(this)
    }

    override fun onStop() {
        BridgeStatus.removeListener(render)
        super.onStop()
    }

    override fun onRequestPermissionsResult(
        requestCode: Int,
        permissions: Array<out String>,
        grantResults: IntArray,
    ) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        if (requestCode != PERMISSION_REQUEST) return
        if (hasMicPermission(this)) {
            startBridge()
        } else {
            messageText.setText(R.string.mic_permission_needed)
        }
    }

    private fun onToggle() {
        if (isRunning) {
            BridgeService.stop(this)
            return
        }
        val missing = missingPermissions(this)
        if (missing.isEmpty()) startBridge() else requestPermissions(missing, PERMISSION_REQUEST)
    }

    private fun startBridge() {
        if (pairingStore.load() == null) {
            messageText.setText(R.string.link_missing)
            return
        }
        messageText.text = ""
        BridgeService.start(this)
    }

    private fun saveLink() {
        val link = PairingLink.parse(linkInput.text.toString())
        if (link == null) {
            messageText.setText(R.string.link_invalid)
            return
        }
        pairingStore.save(link)
        // Clear the field so the token doesn't sit on screen.
        linkInput.text.clear()
        messageText.setText(if (isRunning) R.string.link_saved_restart else R.string.link_saved)
        showPairing()
    }

    private fun showPairing() {
        val link = pairingStore.load()
        pairingText.text = if (link == null) {
            getString(R.string.pairing_none)
        } else {
            getString(R.string.pairing_saved, link.host)
        }
    }

    private fun showSnapshot(snapshot: BridgeSnapshot) {
        isRunning = snapshot.isRunning
        toggle.setText(if (isRunning) R.string.stop else R.string.start)
        connectionText.text = snapshot.connection
        hubStatusText.text = snapshot.hubLabel
        hubDetailText.text = snapshot.hubDetail
        routeText.text = snapshot.route
    }
}
