package app.ratatoskr.android

import org.junit.Assert.*
import org.junit.Test

class SyncClientTest {
    @Test fun validatesServerUrls() {
        assertEquals("https://sync.ratatoskr.example", SyncClient.validateServerUrl("https://sync.ratatoskr.example/extra"))
        assertEquals("http://localhost:8787", SyncClient.validateServerUrl("http://localhost:8787"))
        assertNull(SyncClient.validateServerUrl("http://sync.example.com"))
        assertNull(SyncClient.validateServerUrl("https://user:pass@sync.example.com"))
        assertNull(SyncClient.validateServerUrl("ftp://sync.example.com"))
    }

    @Test fun validatesSafeLinks() {
        assertTrue(SyncClient.isSafeLinkUrl("https://example.com/file.zip"))
        assertTrue(SyncClient.isSafeLinkUrl("http://example.com/file.zip"))
        assertFalse(SyncClient.isSafeLinkUrl("ftp://example.com/file.zip"))
        assertFalse(SyncClient.isSafeLinkUrl("https://user:pass@example.com/file.zip"))
        assertFalse(SyncClient.isSafeLinkUrl("javascript:alert(1)"))
    }

    @Test fun redactsSessionTokenInToString() {
        val session = SyncSession("https://sync.example.com", "super-secret-token", "user@example.com", 4)
        assertFalse(session.toString().contains("super-secret-token"))
        assertTrue(session.toString().contains("<redacted>"))
    }
}
