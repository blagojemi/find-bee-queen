package lab.mgb.findqueen.detection

import kotlin.math.max
import kotlin.math.min

/**
 * Letterbox placement of an image inside the square model input: the image is scaled by
 * [scale] and its top-left corner sits at ([padX], [padY]) input pixels; the rest is grey.
 */
data class Letterbox(val inputSize: Int, val scale: Float, val padX: Float, val padY: Float) {
    companion object {
        fun fit(imageWidth: Int, imageHeight: Int, inputSize: Int): Letterbox {
            val scale = inputSize.toFloat() / max(imageWidth, imageHeight)
            return Letterbox(
                inputSize = inputSize,
                scale = scale,
                padX = (inputSize - imageWidth * scale) / 2f,
                padY = (inputSize - imageHeight * scale) / 2f,
            )
        }
    }
}

/** A box in image pixels (left, top, right, bottom) with its score. Pure Kotlin for unit tests. */
data class ScoredBox(val left: Float, val top: Float, val right: Float, val bottom: Float, val score: Float) {
    val area: Float get() = max(0f, right - left) * max(0f, bottom - top)

    fun iou(other: ScoredBox): Float {
        val w = min(right, other.right) - max(left, other.left)
        val h = min(bottom, other.bottom) - max(top, other.top)
        if (w <= 0f || h <= 0f) return 0f
        val inter = w * h
        return inter / (area + other.area - inter)
    }
}

/**
 * Decodes the raw output of an Ultralytics YOLOv8 TFLite export: shape [1, 4 + classes, N],
 * row-major, so value (row r, candidate i) is at `r * N + i`. Rows 0..3 are the box centre x,
 * centre y, width and height as fractions of the square input; row 4 + c is the class score
 * (already 0..1). Boxes are mapped back from the letterboxed input to image pixels.
 */
object YoloDecoder {
    fun decode(
        output: FloatArray,
        candidates: Int,
        classIndex: Int,
        scoreThreshold: Float,
        letterbox: Letterbox,
        imageWidth: Int,
        imageHeight: Int,
        iouThreshold: Float = 0.5f,
        maxResults: Int = 5,
    ): List<ScoredBox> {
        val scoreRow = (4 + classIndex) * candidates
        val size = letterbox.inputSize.toFloat()
        val boxes = ArrayList<ScoredBox>()
        for (i in 0 until candidates) {
            val score = output[scoreRow + i]
            if (score < scoreThreshold) continue
            val cx = output[i] * size
            val cy = output[candidates + i] * size
            val w = output[2 * candidates + i] * size
            val h = output[3 * candidates + i] * size
            boxes += ScoredBox(
                left = ((cx - w / 2 - letterbox.padX) / letterbox.scale).coerceIn(0f, imageWidth.toFloat()),
                top = ((cy - h / 2 - letterbox.padY) / letterbox.scale).coerceIn(0f, imageHeight.toFloat()),
                right = ((cx + w / 2 - letterbox.padX) / letterbox.scale).coerceIn(0f, imageWidth.toFloat()),
                bottom = ((cy + h / 2 - letterbox.padY) / letterbox.scale).coerceIn(0f, imageHeight.toFloat()),
                score = score,
            )
        }
        return nms(boxes, iouThreshold, maxResults)
    }

    /** Greedy non-maximum suppression: keeps the best box of each overlapping group. */
    fun nms(boxes: List<ScoredBox>, iouThreshold: Float, maxResults: Int): List<ScoredBox> {
        val kept = ArrayList<ScoredBox>()
        for (b in boxes.sortedByDescending { it.score }) {
            if (b.area <= 0f) continue
            if (kept.none { it.iou(b) > iouThreshold }) kept += b
            if (kept.size == maxResults) break
        }
        return kept
    }
}
