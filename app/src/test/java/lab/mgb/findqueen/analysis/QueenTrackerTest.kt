package lab.mgb.findqueen.analysis

import lab.mgb.findqueen.detection.ScoredBox
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class QueenTrackerTest {
    private val w = 960
    private val h = 1280

    /** A 50 x 50 px queen centred at (x, y). */
    private fun q(x: Float, y: Float, score: Float = 0.6f) = ScoredBox(x - 25, y - 25, x + 25, y + 25, score)

    @Test
    fun `a single detection is not shown`() {
        val t = QueenTracker()
        val u = t.update(listOf(q(400f, 600f)), w, h, 0)
        assertTrue(u.shown.isEmpty())
        assertEquals(1, u.candidates)
    }

    @Test
    fun `seen twice in the same place is shown and reported once as new`() {
        val t = QueenTracker()
        t.update(listOf(q(400f, 600f)), w, h, 0)
        val u = t.update(listOf(q(410f, 605f)), w, h, 800)
        assertEquals(1, u.shown.size)
        assertTrue(u.newlyConfirmed)
        assertEquals(2, u.shown[0].hits)
        assertFalse(t.update(listOf(q(415f, 610f)), w, h, 1600).newlyConfirmed)
    }

    @Test
    fun `a detection far away does not confirm another one`() {
        val t = QueenTracker()
        t.update(listOf(q(100f, 100f)), w, h, 0)
        val u = t.update(listOf(q(800f, 1100f)), w, h, 1000)
        assertTrue(u.shown.isEmpty())
        assertEquals(2, u.candidates)
    }

    @Test
    fun `weak detections continue a track but cannot start one`() {
        val t = QueenTracker()
        assertEquals(0, t.update(listOf(q(400f, 600f, 0.3f)), w, h, 0).candidates)
        t.update(listOf(q(400f, 600f, 0.5f)), w, h, 100)
        val u = t.update(listOf(q(405f, 600f, 0.3f)), w, h, 900)
        assertEquals(1, u.shown.size)
        assertEquals(0.5f, u.shown[0].bestScore, 1e-6f)
    }

    @Test
    fun `the allowed move grows with time since last seen`() {
        // 150 px away: too far after 0.1 s (gate ~77 px), fine after 1.5 s (gate ~192 px).
        val fast = QueenTracker()
        fast.update(listOf(q(400f, 600f)), w, h, 0)
        assertTrue(fast.update(listOf(q(550f, 600f)), w, h, 100).shown.isEmpty())
        val slow = QueenTracker()
        slow.update(listOf(q(400f, 600f)), w, h, 0)
        assertEquals(1, slow.update(listOf(q(550f, 600f)), w, h, 1500).shown.size)
    }

    @Test
    fun `a confirmed queen is held for one missed check, then disappears`() {
        val t = QueenTracker()
        t.update(listOf(q(400f, 600f)), w, h, 0)
        assertTrue(t.update(listOf(q(400f, 600f)), w, h, 500).shown.single().fresh)
        val held = t.update(emptyList(), w, h, 900).shown.single()
        assertFalse(held.fresh)
        assertTrue(t.update(emptyList(), w, h, 1300).shown.isEmpty())
    }

    @Test
    fun `a held queen is not shown after the hold time`() {
        val t = QueenTracker()
        t.update(listOf(q(400f, 600f)), w, h, 0)
        t.update(listOf(q(400f, 600f)), w, h, 500)
        assertTrue(t.update(emptyList(), w, h, 2100).shown.isEmpty())
    }

    @Test
    fun `found again after a miss she is fresh again`() {
        val t = QueenTracker()
        t.update(listOf(q(400f, 600f)), w, h, 0)
        t.update(listOf(q(400f, 600f)), w, h, 500)
        t.update(emptyList(), w, h, 1000)
        assertTrue(t.update(listOf(q(405f, 600f)), w, h, 1500).shown.single().fresh)
    }

    @Test
    fun `a candidate not seen again is forgotten`() {
        val t = QueenTracker()
        t.update(listOf(q(400f, 600f)), w, h, 0)
        val u = t.update(listOf(q(400f, 600f)), w, h, 3500)
        assertTrue(u.shown.isEmpty())
        assertEquals(1, u.candidates)
    }

    @Test
    fun `the box is smoothed toward new detections`() {
        val t = QueenTracker()
        t.update(listOf(q(400f, 600f)), w, h, 0)
        val box = t.update(listOf(q(420f, 600f)), w, h, 500).shown[0].box
        assertEquals(410f, (box.left + box.right) / 2f, 1e-3f)
    }

    @Test
    fun `reset forgets all tracks`() {
        val t = QueenTracker()
        t.update(listOf(q(400f, 600f)), w, h, 0)
        t.reset()
        assertTrue(t.update(listOf(q(400f, 600f)), w, h, 100).shown.isEmpty())
    }
}
