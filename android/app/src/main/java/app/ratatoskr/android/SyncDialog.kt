package app.ratatoskr.android

import android.app.Activity
import android.app.AlertDialog
import android.text.InputType
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import java.util.concurrent.Executors

/** In-memory vault for the optional sync session token (never persisted to disk). */
object SyncSessionVault {
    @Volatile
    var current: SyncSession? = null
}

/** Simple dialog for optional safe metadata sync on Android. */
object SyncDialog {
    private const val DEFAULT_SERVER = "https://ratatoskr-sync.sajjad-kazemi-edu.workers.dev"
    private val worker = Executors.newSingleThreadExecutor()

    fun show(activity: Activity) {
        val density = activity.resources.displayMetrics.density
        val pad = (16 * density).toInt()
        val box = LinearLayout(activity).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(pad, pad / 2, pad, pad)
        }
        val active = SyncSessionVault.current
        if (active != null) {
            box.addView(TextView(activity).apply {
                text = "${active.email}\n${active.serverUrl}\nrev: ${active.revision}"
            })
            AlertDialog.Builder(activity)
                .setTitle("Sync")
                .setView(ScrollView(activity).apply { addView(box) })
                .setNegativeButton(R.string.cancel, null)
                .setNeutralButton("Log out") { _, _ ->
                    val old = SyncSessionVault.current
                    SyncSessionVault.current = null
                    if (old != null) worker.execute { runCatching { SyncClient.logout(old) } }
                }
                .setPositiveButton("Sync now") { _, _ ->
                    worker.execute {
                        val result = runCatching {
                            val pulled = SyncClient.pullSince(active)
                            SyncSessionVault.current = active.copy(revision = pulled.latestRevision)
                            pulled.links.size
                        }
                        activity.runOnUiThread {
                            val msg = result.fold(
                                onSuccess = { "Synced $it link(s)" },
                                onFailure = { "Sync failed: ${it.message}" },
                            )
                            Toast.makeText(activity, msg, Toast.LENGTH_SHORT).show()
                        }
                    }
                }
                .show()
            return
        }

        val serverInput = EditText(activity).apply {
            hint = DEFAULT_SERVER
            setText(DEFAULT_SERVER)
            inputType = InputType.TYPE_TEXT_VARIATION_URI
        }
        val emailInput = EditText(activity).apply {
            hint = "Email"
            inputType = InputType.TYPE_TEXT_VARIATION_EMAIL_ADDRESS
        }
        val passwordInput = EditText(activity).apply {
            hint = "Password (min 10 chars)"
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_PASSWORD
        }
        box.addView(serverInput)
        box.addView(emailInput)
        box.addView(passwordInput)

        val runAuth: (Boolean) -> Unit = { register ->
            val server = serverInput.text.toString()
            val email = emailInput.text.toString()
            val password = passwordInput.text.toString()
            passwordInput.text.clear()
            worker.execute {
                val result = runCatching {
                    if (register) SyncClient.register(server, email, password)
                    else SyncClient.login(server, email, password)
                }
                activity.runOnUiThread {
                    result.onSuccess { session ->
                        SyncSessionVault.current = session
                        Toast.makeText(activity, "Signed in: ${session.email}", Toast.LENGTH_SHORT).show()
                    }.onFailure { error ->
                        Toast.makeText(activity, "Auth failed: ${error.message}", Toast.LENGTH_SHORT).show()
                    }
                }
            }
        }

        AlertDialog.Builder(activity)
            .setTitle("Sync (optional)")
            .setMessage("Only safe http/https links are synced. No files, cookies, or passwords leave this device.")
            .setView(ScrollView(activity).apply { addView(box) })
            .setNegativeButton(R.string.cancel, null)
            .setNeutralButton("Create account") { _, _ -> runAuth(true) }
            .setPositiveButton("Log in") { _, _ -> runAuth(false) }
            .show()
    }
}
