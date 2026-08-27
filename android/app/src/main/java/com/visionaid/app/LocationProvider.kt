package com.visionaid.app

import android.Manifest
import android.content.Context
import android.content.pm.PackageManager
import android.location.Location
import android.util.Log
import androidx.core.content.ContextCompat
import com.google.android.gms.location.*

/**
 * LocationProvider — gets the phone's GPS coordinates.
 * Sends them with every voice request so the agent can answer
 * "where am I?", "weather here", "find pharmacies near me".
 */
class LocationProvider(private val context: Context) {

    private val TAG = "LocationProvider"
    private val fusedClient = LocationServices.getFusedLocationProviderClient(context)
    private var lastLocation: Location? = null

    private val locationRequest = LocationRequest.Builder(
        Priority.PRIORITY_HIGH_ACCURACY, 5000L   // update every 5 seconds
    ).apply {
        setMinUpdateIntervalMillis(2000L)
    }.build()

    private val locationCallback = object : LocationCallback() {
        override fun onLocationResult(result: LocationResult) {
            lastLocation = result.lastLocation
            Log.d(TAG, "Location: ${lastLocation?.latitude}, ${lastLocation?.longitude}")
        }
    }

    fun start() {
        if (!hasPermission()) return
        fusedClient.requestLocationUpdates(locationRequest, locationCallback, null)
    }

    fun stop() {
        fusedClient.removeLocationUpdates(locationCallback)
    }

    fun getLastLocation(): Location? = lastLocation

    private fun hasPermission() =
        ContextCompat.checkSelfPermission(context, Manifest.permission.ACCESS_FINE_LOCATION) ==
                PackageManager.PERMISSION_GRANTED
}
