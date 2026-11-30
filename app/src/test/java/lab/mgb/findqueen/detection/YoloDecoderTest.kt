package lab.mgb.findqueen.detection

import org.junit.Assert.assertEquals
import org.junit.Test

class YoloDecoderTest {
    /** Builds a [1, 4 + classes, n] output from (cx, cy, w, h, score...) candidates. */
    private fun output(vararg cands: FloatArray): FloatArray {
        val rows = cands[0].size
        val n = cands.size
        return FloatArray(rows * n) { idx -> cands[idx % n][idx / n] }
    }

    @Test
    fun `letterbox of a portrait frame pads left and right`() {
        val lb = Letterbox.fit(960, 1280, 960)
        assertEquals(0.75f, lb.scale, 1e-6f)
        assertEquals(120f, lb.padX, 1e-4f)
        assertEquals(0f, lb.padY, 1e-4f)
    }

    @Test
    fun `box is mapped back from the letterboxed input to image pixels`() {
        // 960 x 1280 frame in a 960 input: scale 0.75, 120 px grey on each side.
        val lb = Letterbox.fit(960, 1280, 960)
        // Centre of the input, 96 x 96 input px -> centre of the frame, 128 x 128 image px.
        val out = output(floatArrayOf(0.5f, 0.5f, 0.1f, 0.1f, 0.9f))
        val boxes = YoloDecoder.decode(out, 1, 0, 0.25f, lb, 960, 1280)
        assertEquals(1, boxes.size)
        val b = boxes[0]
        assertEquals(416f, b.left, 1e-3f)
        assertEquals(576f, b.top, 1e-3f)
        assertEquals(544f, b.right, 1e-3f)
        assertEquals(704f, b.bottom, 1e-3f)
        assertEquals(0.9f, b.score, 1e-6f)
    }

    @Test
    fun `low scores are dropped and overlapping boxes merged`() {
        val lb = Letterbox.fit(100, 100, 100)
        val out = output(
            floatArrayOf(0.5f, 0.5f, 0.2f, 0.2f, 0.8f),
            floatArrayOf(0.51f, 0.5f, 0.2f, 0.2f, 0.7f),  // same queen, slightly shifted
            floatArrayOf(0.1f, 0.1f, 0.1f, 0.1f, 0.6f),   // another place
            floatArrayOf(0.9f, 0.9f, 0.1f, 0.1f, 0.1f),   // below threshold
        )
        val boxes = YoloDecoder.decode(out, 4, 0, 0.25f, lb, 100, 100)
        assertEquals(listOf(0.8f, 0.6f), boxes.map { it.score })
    }

    @Test
    fun `boxes are clipped to the image`() {
        val lb = Letterbox.fit(100, 100, 100)
        val out = output(floatArrayOf(0.02f, 0.98f, 0.1f, 0.1f, 0.9f))
        val b = YoloDecoder.decode(out, 1, 0, 0.25f, lb, 100, 100).single()
        assertEquals(0f, b.left, 1e-4f)
        assertEquals(100f, b.bottom, 1e-4f)
    }

    @Test
    fun `second class row is read for class index 1`() {
        val lb = Letterbox.fit(100, 100, 100)
        val out = output(floatArrayOf(0.5f, 0.5f, 0.2f, 0.2f, 0.1f, 0.95f))
        assertEquals(0, YoloDecoder.decode(out, 1, 0, 0.25f, lb, 100, 100).size)
        assertEquals(0.95f, YoloDecoder.decode(out, 1, 1, 0.25f, lb, 100, 100).single().score, 1e-6f)
    }
}
