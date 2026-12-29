package app.ratatoskr.android

import org.json.JSONArray
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URI
import java.net.URL

data class SyncSession(
    val serverUrl: String,
    val token: String,
    val email: String,
    val revision: Long = 0L,
) {
    override fun toString(): String = "SyncSession(server=$serverUrl, email=$email, token=<redacted>, rev=$revision)"
}

data class SyncedLink(
    val itemId: String,
    val url: String?,
    val deleted: Boolean,
    val updatedAt: Long,
    val revision: Long,
)

data class SyncPullResult(
    val links: List<SyncedLink>,
    val latestRevision: Long,
    val hasMore: Boolean,
)

/**
 * Client for the Ratatoskr Cloudflare Workers + D1 safe metadata sync API.
 * Only safe http/https links are transmitted; never cookies, passwords, or files.
 */
object SyncClient {
    private const val TIMEOUT_MS = 15_000

    fun validateServerUrl(raw: String): String? {
        val uri = runCatching { URI(raw.trim()) }.getOrNull() ?: return null
        if (!uri.userInfo.isNullOrEmpty()) return null
        val host = uri.host?.takeIf { it.isNotBlank() } ?: return null
        val isLocal = host == "localhost" || host == "127.0.0.1"
        val scheme = uri.scheme?.lowercase() ?: return null
        if (scheme != "https" && !(scheme == "http" && isLocal)) return null
        val port = if (uri.port > 0) ":${uri.port}" else ""
        return "$scheme://$host$port"
    }

    fun isSafeLinkUrl(raw: String?): Boolean {
        if (raw.isNullOrBlank()) return false
        val uri = runCatching { URI(raw.trim()) }.getOrNull() ?: return false
        if (!uri.userInfo.isNullOrEmpty()) return false
        val scheme = uri.scheme?.lowercase() ?: return false
        return (scheme == "https" || scheme == "http") && !uri.host.isNullOrBlank()
    }

    fun register(serverUrl: String, email: String, password: String, deviceName: String = "Android"): SyncSession =
        authenticate(serverUrl, "/auth/register", email, password, deviceName)

    fun login(serverUrl: String, email: String, password: String, deviceName: String = "Android"): SyncSession =
        authenticate(serverUrl, "/auth/login", email, password, deviceName)

    private fun authenticate(
        serverUrl: String,
        path: String,
        email: String,
        password: String,
        deviceName: String,
    ): SyncSession {
        val base = validateServerUrl(serverUrl) ?: throw IllegalArgumentException("Invalid sync server URL")
        val body = JSONObject()
            .put("email", email.trim())
            .put("password", password)
            .put("deviceName", deviceName)
        val json = postJson("$base$path", null, body)
        val token = json.getString("token")
        val user = json.getJSONObject("user")
        return SyncSession(base, token, user.optString("email", email.trim()), 0L)
    }

    fun logout(session: SyncSession) {
        postJson("${session.serverUrl}/auth/logout", session.token, JSONObject())
    }

    fun pushLinks(session: SyncSession, links: List<SyncedLink>): Long {
        val items = JSONArray()
        for (link in links.take(100)) {
            if (!link.deleted && !isSafeLinkUrl(link.url)) {
                throw IllegalArgumentException("Unsafe link URL rejected")
            }
            val item = JSONObject()
                .put("kind", "link")
                .put("itemId", link.itemId)
                .put("deleted", link.deleted)
                .put("updatedAt", link.updatedAt)
                .put("payload", if (link.deleted) JSONObject() else JSONObject().put("url", link.url))
            items.put(item)
        }
        val response = postJson("${session.serverUrl}/sync/push", session.token, JSONObject().put("items", items))
        return response.optLong("latestRevision", session.revision)
    }

    fun pullSince(session: SyncSession, since: Long = session.revision, limit: Int = 200): SyncPullResult {
        val clamped = limit.coerceIn(1, 500)
        val response = getJson("${session.serverUrl}/sync/pull?since=${since.coerceAtLeast(0)}&limit=$clamped", session.token)
        val array = response.optJSONArray("items") ?: JSONArray()
        val links = mutableListOf<SyncedLink>()
        for (index in 0 until array.length()) {
            val obj = array.getJSONObject(index)
            if (obj.optString("kind") != "link") continue
            val deleted = obj.optBoolean("deleted", false)
            val url = if (deleted) null else obj.optJSONObject("payload")?.optString("url")
            if (!deleted && !isSafeLinkUrl(url)) continue
            links += SyncedLink(
                itemId = obj.getString("itemId"),
                url = url,
                deleted = deleted,
                updatedAt = obj.optLong("updatedAt", 0L),
                revision = obj.optLong("revision", 0L),
            )
        }
        return SyncPullResult(
            links = links,
            latestRevision = response.optLong("latestRevision", since),
            hasMore = response.optBoolean("hasMore", false),
        )
    }

    private fun getJson(url: String, token: String): JSONObject {
        val connection = (URL(url).openConnection() as HttpURLConnection).apply {
            requestMethod = "GET"
            connectTimeout = TIMEOUT_MS
            readTimeout = TIMEOUT_MS
            setRequestProperty("Authorization", "Bearer $token")
        }
        return readJson(connection)
    }

    private fun postJson(url: String, token: String?, body: JSONObject): JSONObject {
        val bytes = body.toString().toByteArray(Charsets.UTF_8)
        val connection = (URL(url).openConnection() as HttpURLConnection).apply {
            requestMethod = "POST"
            doOutput = true
            connectTimeout = TIMEOUT_MS
            readTimeout = TIMEOUT_MS
            setRequestProperty("Content-Type", "application/json; charset=utf-8")
            if (token != null) setRequestProperty("Authorization", "Bearer $token")
            outputStream.use { it.write(bytes) }
        }
        return readJson(connection)
    }

    private fun readJson(connection: HttpURLConnection): JSONObject {
        try {
            val code = connection.responseCode
            val stream = if (code in 200..299) connection.inputStream else connection.errorStream
            val text = stream?.bufferedReader(Charsets.UTF_8)?.use { it.readText() }.orEmpty()
            val json = if (text.isNotBlank()) runCatching { JSONObject(text) }.getOrDefault(JSONObject()) else JSONObject()
            if (code !in 200..299) {
                throw IllegalStateException(json.optString("error").ifBlank { "HTTP $code" })
            }
            return json
        } finally {
            connection.disconnect()
        }
    }
}
