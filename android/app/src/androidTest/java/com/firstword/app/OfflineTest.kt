package com.firstword.app

import android.content.pm.PackageManager
import com.firstword.app.model.ModelStore
import androidx.test.platform.app.InstrumentationRegistry
import org.junit.Assert.assertEquals
import org.junit.Test

/** ONNX Runtime's Android library brings network permissions and a usage-reporting component. Neither may ship. */
class OfflineTest {
    private val context = InstrumentationRegistry.getInstrumentation().targetContext
    private val app = context.packageManager.getPackageInfo(
        context.packageName, PackageManager.GET_PERMISSIONS or PackageManager.GET_PROVIDERS,
    )

    @Test fun theAppCannotUseTheNetwork() =
        assertEquals(emptyList<String>(), app.requestedPermissions.orEmpty().filter { it.startsWith("android.permission.") })

    @Test fun usageReportingIsRemoved() =
        assertEquals(emptyList<String>(), app.providers.orEmpty().map { it.name }.filter { "onnxruntime" in it })

    @Test fun usageReportingIsOffBeforeTheModelLoads() {
        ModelStore(context).load().second.close()
        assertEquals("1", System.getenv("ORT_DISABLE_TELEMETRY"))
    }
}
