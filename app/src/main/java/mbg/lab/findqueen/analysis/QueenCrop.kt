package mbg.lab.findqueen.analysis

import kotlin.math.max
import kotlin.math.min

/**
 * The square around a queen candidate that the crop classifier looks at, as in training
 * (tools/queen_detector/train_crop_classifier.py): [CONTEXT] x the box's longer side, centred
 * on the box, scaled to size x size. What falls outside the frame stays black, as there.
 * [src*] is the part inside the frame (frame pixels), [dst*] where it lands in the crop.
 *
 * Pure Kotlin; unit-tested without Android.
 */
data class QueenCrop(
    val srcLeft: Float, val srcTop: Float, val srcRight: Float, val srcBottom: Float,
    val dstLeft: Float, val dstTop: Float, val dstRight: Float, val dstBottom: Float,
) {
    companion object {
        const val CONTEXT = 1.5f

        /** Null if the square doesn't overlap the frame. */
        fun of(
            left: Float, top: Float, right: Float, bottom: Float,
            imageWidth: Int, imageHeight: Int, size: Int,
        ): QueenCrop? {
            val side = CONTEXT * max(right - left, bottom - top)
            if (side <= 0f) return null
            val x0 = (left + right) / 2 - side / 2
            val y0 = (top + bottom) / 2 - side / 2
            val sl = max(x0, 0f)
            val st = max(y0, 0f)
            val sr = min(x0 + side, imageWidth.toFloat())
            val sb = min(y0 + side, imageHeight.toFloat())
            if (sr <= sl || sb <= st) return null
            val scale = size / side
            return QueenCrop(
                sl, st, sr, sb,
                (sl - x0) * scale, (st - y0) * scale, (sr - x0) * scale, (sb - y0) * scale,
            )
        }
    }
}
