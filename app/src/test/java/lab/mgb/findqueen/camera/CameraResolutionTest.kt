package lab.mgb.findqueen.camera

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class CameraResolutionTest {
    @Test
    fun `stored names round-trip`() {
        for (r in CameraResolution.entries) assertEquals(r, CameraResolution.fromKey(r.name))
    }

    @Test
    fun `missing or unknown values fall back to the default`() {
        assertEquals(CameraResolution.HIGHEST, CameraResolution.fromKey(null))
        assertEquals(CameraResolution.HIGHEST, CameraResolution.fromKey("ULTRA"))
    }

    @Test
    fun `levels grow and stay 4 to 3`() {
        val levels = CameraResolution.entries
        for (i in 1 until levels.size) assertTrue(levels[i].width > levels[i - 1].width)
        for (r in levels) assertEquals(4 * r.height, 3 * r.width)
    }
}
