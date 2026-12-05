package com.arthsaarthi.app

import android.content.ComponentName
import android.content.ContentValues
import android.content.Context
import android.content.Intent
import android.content.ServiceConnection
import android.os.Build
import android.os.Environment
import android.os.IBinder
import android.provider.MediaStore
import android.util.Log
import com.getcapacitor.JSObject
import com.getcapacitor.Plugin
import com.getcapacitor.PluginCall
import com.getcapacitor.PluginMethod
import com.getcapacitor.annotation.CapacitorPlugin
import java.io.File
import java.net.HttpURLConnection
import java.net.URL

import androidx.core.content.ContextCompat

/**
 * Capacitor plugin that bridges the React frontend to the Python backend.
 *
 * Provides:
 * - getApiConfig() → { host, port } — mirrors Electron's ipcMain.handle('get-api-config')
 * - startBackend() → starts the BackendService if not running
 * - getBackendStatus() → { running, port }
 *
 * The frontend calls these methods via:
 *   import { PythonBackend } from './capacitor-plugins/PythonBackend';
 *   const config = await PythonBackend.getApiConfig();
 */
@CapacitorPlugin(name = "PythonBackend")
class PythonBackendPlugin : Plugin() {

    companion object {
        private const val TAG = "PythonBackendPlugin"
        private const val HEALTH_CHECK_INTERVAL_MS = 500L
        private const val HEALTH_CHECK_MAX_RETRIES = 60 // 30 seconds max wait
    }

    private var backendService: BackendService? = null
    private var isServiceBound = false

    private val serviceConnection = object : ServiceConnection {
        override fun onServiceConnected(name: ComponentName?, service: IBinder?) {
            val binder = service as BackendService.BackendBinder
            backendService = binder.getService()
            isServiceBound = true
            Log.i(TAG, "BackendService connected")
        }

        override fun onServiceDisconnected(name: ComponentName?) {
            backendService = null
            isServiceBound = false
            Log.w(TAG, "BackendService disconnected")
        }
    }

    override fun load() {
        super.load()
        // Start as foreground service and bind to BackendService when plugin loads
        val intent = Intent(context, BackendService::class.java)
        ContextCompat.startForegroundService(context, intent)
        context.bindService(intent, serviceConnection, Context.BIND_AUTO_CREATE)
        Log.i(TAG, "PythonBackendPlugin loaded — starting BackendService as Foreground Service")
    }

    /**
     * Returns the API configuration (host and port) for the frontend.
     * Ensures BackendService is started, then waits until backend is ready.
     */
    @PluginMethod
    fun getApiConfig(call: PluginCall) {
        Thread {
            try {
                // Ensure service is running
                if (!BackendService.isRunning.get()) {
                    Log.i(TAG, "BackendService is not running; starting foreground service...")
                    val intent = Intent(context, BackendService::class.java)
                    ContextCompat.startForegroundService(context, intent)
                }

                // Wait for the backend to start
                val port = waitForBackendReady()
                if (port > 0) {
                    val result = JSObject()
                    result.put("host", "127.0.0.1")
                    result.put("port", port)
                    call.resolve(result)
                } else {
                    call.reject("Backend failed to start within timeout")
                }
            } catch (e: Exception) {
                Log.e(TAG, "Error getting API config", e)
                call.reject("Backend error: ${e.message}")
            }
        }.start()
    }

    /**
     * Returns the current backend status.
     */
    @PluginMethod
    fun getBackendStatus(call: PluginCall) {
        val result = JSObject()
        result.put("running", BackendService.isRunning.get())
        result.put("port", BackendService.backendPort)
        call.resolve(result)
    }

    /**
     * Waits for the backend HTTP server to be ready by polling a health endpoint.
     * Returns the port number when ready, or -1 if timeout.
     */
    private fun waitForBackendReady(): Int {
        for (i in 0 until HEALTH_CHECK_MAX_RETRIES) {
            val port = BackendService.backendPort
            if (port > 0 && BackendService.isRunning.get()) {
                try {
                    val url = URL("http://127.0.0.1:$port/api/v1/auth/status")
                    val conn = url.openConnection() as HttpURLConnection
                    conn.connectTimeout = 2000
                    conn.readTimeout = 2000
                    conn.requestMethod = "GET"
                    val responseCode = conn.responseCode
                    conn.disconnect()

                    if (responseCode in 200..299) {
                        Log.i(TAG, "Backend is ready on port $port (attempt ${i + 1})")
                        return port
                    }
                } catch (e: Exception) {
                    // Server not yet ready — keep waiting
                    Log.d(TAG, "Health check attempt ${i + 1} failed: ${e.message}")
                }
            }
            Thread.sleep(HEALTH_CHECK_INTERVAL_MS)
        }
        Log.e(TAG, "Backend health check timed out after $HEALTH_CHECK_MAX_RETRIES retries")
        return -1
    }

    override fun handleOnDestroy() {
        super.handleOnDestroy()
        if (isServiceBound) {
            context.unbindService(serviceConnection)
            isServiceBound = false
        }
    }

    /**
     * Enables daily background snapshots using WorkManager.
     */
    @PluginMethod
    fun enableDailySnapshot(call: PluginCall) {
        try {
            val constraints = androidx.work.Constraints.Builder()
                .setRequiredNetworkType(androidx.work.NetworkType.CONNECTED)
                .build()

            val snapshotRequest = androidx.work.PeriodicWorkRequestBuilder<SnapshotWorker>(
                1, java.util.concurrent.TimeUnit.DAYS
            )
            .setConstraints(constraints)
            .build()

            androidx.work.WorkManager.getInstance(context).enqueueUniquePeriodicWork(
                "daily_portfolio_snapshot",
                androidx.work.ExistingPeriodicWorkPolicy.KEEP,
                snapshotRequest
            )
            
            Log.i(TAG, "Daily background snapshot enabled via WorkManager")
            val result = JSObject()
            result.put("success", true)
            call.resolve(result)
        } catch (e: Exception) {
            Log.e(TAG, "Failed to enable daily snapshot", e)
            call.reject("Error enabling background snapshot: ${e.message}")
        }
    }

    /**
     * Disables daily background snapshots.
     */
    @PluginMethod
    fun disableDailySnapshot(call: PluginCall) {
        try {
            androidx.work.WorkManager.getInstance(context).cancelUniqueWork("daily_portfolio_snapshot")
            Log.i(TAG, "Daily background snapshot disabled")
            val result = JSObject()
            result.put("success", true)
            call.resolve(result)
        } catch (e: Exception) {
            Log.e(TAG, "Failed to disable daily snapshot", e)
            call.reject("Error disabling background snapshot: ${e.message}")
        }
    }

    /**
     * Saves a text/JSON file directly to the device Downloads folder.
     * Required on Android WebView because <a download href="blob:..."> is a no-op.
     */
    @PluginMethod
    fun saveFileToDownloads(call: PluginCall) {
        val filename = call.getString("filename") ?: "arthsaarthi_backup.json"
        val content = call.getString("content")
        val mimeType = call.getString("mimeType") ?: "application/json"

        if (content == null) {
            call.reject("Missing file content")
            return
        }

        Thread {
            try {
                val bytes = content.toByteArray(Charsets.UTF_8)
                val location: String

                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                    val values = ContentValues().apply {
                        put(MediaStore.MediaColumns.DISPLAY_NAME, filename)
                        put(MediaStore.MediaColumns.MIME_TYPE, mimeType)
                        put(MediaStore.MediaColumns.RELATIVE_PATH, Environment.DIRECTORY_DOWNLOADS)
                        put(MediaStore.MediaColumns.IS_PENDING, 1)
                    }
                    val resolver = context.contentResolver
                    val uri = resolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, values)
                        ?: throw IllegalStateException("MediaStore.Downloads.insert returned null")

                    resolver.openOutputStream(uri)?.use { out ->
                        out.write(bytes)
                        out.flush()
                    } ?: throw IllegalStateException("Failed to open output stream for $uri")

                    values.clear()
                    values.put(MediaStore.MediaColumns.IS_PENDING, 0)
                    resolver.update(uri, values, null, null)

                    location = "Downloads/$filename"
                    Log.i(TAG, "Saved backup file to MediaStore Downloads: $uri ($location, ${bytes.size} bytes)")
                } else {
                    val dir = context.getExternalFilesDir(Environment.DIRECTORY_DOWNLOADS) ?: context.filesDir
                    if (!dir.exists()) {
                        dir.mkdirs()
                    }
                    val outFile = File(dir, filename)
                    outFile.writeBytes(bytes)
                    location = outFile.absolutePath
                    Log.i(TAG, "Saved backup file to legacy Downloads dir: $location (${bytes.size} bytes)")
                }

                val result = JSObject()
                result.put("success", true)
                result.put("location", location)
                call.resolve(result)
            } catch (e: Exception) {
                Log.e(TAG, "Failed to save file '$filename' to Downloads", e)
                call.reject("Failed to save file: ${e.message}")
            }
        }.start()
    }
}
