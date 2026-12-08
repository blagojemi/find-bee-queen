package mbg.lab.findqueen.analysis

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class QueenCropTest {
    private fun assertCrop(expected: List<Float>, crop: QueenCrop?) {
        val c = requireNotNull(crop)
        val actual = listOf(c.srcLeft, c.srcTop, c.srcRight, c.srcBottom, c.dstLeft, c.dstTop, c.dstRight, c.dstBottom)
        expected.zip(actual).forEach { (e, a) -> assertEquals(e, a, 0.01f) }
    }

    @Test
    fun `square of 1_5x the longer side, centred on the box`() {
        // 40 x 80 box centred at (500, 400): 120 px square from (440, 340).
        assertCrop(
            listOf(440f, 340f, 560f, 460f, 0f, 0f, 128f, 128f),
            QueenCrop.of(480f, 360f, 520f, 440f, 1920, 1080, 128),
        )
    }

    @Test
    fun `part outside the frame stays empty`() {
        // 60 px box at the top-left corner: 90 px square from (-15, -15); 15 px (= 21.3 of 128) is outside.
        assertCrop(
            listOf(0f, 0f, 75f, 75f, 21.33f, 21.33f, 128f, 128f),
            QueenCrop.of(0f, 0f, 60f, 60f, 1920, 1080, 128),
        )
    }

    @Test
    fun `empty box or square off the frame gives nothing`() {
        assertNull(QueenCrop.of(10f, 10f, 10f, 10f, 100, 100, 128))
        assertNull(QueenCrop.of(-200f, -200f, -100f, -100f, 100, 100, 128))
    }
}
