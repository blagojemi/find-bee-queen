package mbg.lab.findqueen.detection

import android.content.Context
import android.graphics.Bitmap
import android.os.SystemClock
import androidx.core.graphics.scale
import mbg.lab.findqueen.analysis.BeeVerdict
import mbg.lab.findqueen.analysis.CentreCrop
import org.tensorflow.lite.DataType
import org.tensorflow.lite.Interpreter
import java.io.Closeable
import java.io.FileInputStream
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.nio.FloatBuffer
import java.nio.channels.FileChannel

/**
 * Result of one bee check: the verdict uses the higher of the whole-frame and centre-crop
 * scores; both are kept for the debug log.
 */
data class BeeCheckResult(
    val verdict: BeeVerdict,
    val inferenceMs: Long,
    val fullScore: Float,
    val cropScore: Float,
)

/**
 * Fast whole-frame classifier: "are there honey bees (Apis mellifera carnica) on this
 * comb frame?". Expects a small TFLite image classifier in assets/[MODEL_FILE] (MediaPipe Model
 * Maker export, see tools/bee_check): float input, pixels 0..1 (its metadata: mean 0, std 255),
 * the image stretched to the input size, outputs in the order of [LABELS].
 *
 * Each frame is scored twice: whole, and the centre [CROP_FRACTION] of it, and the higher
 * score wins. The crop helps when the comb fills only part of the view; phone test
 * 2026-10-15: comb at a distance went from 1/36 to 16/36 green.
 *
 * Kept cheap on purpose: load the model once, shrink the frame before inference and use few
 * threads.
 */
class BeeChecker private constructor(
    private val interpreter: Interpreter,
) : Closeable {
    private val inputShape = interpreter.getInputTensor(0).shape()
    private val inputHeight = inputShape[1]
    private val inputWidth = inputShape[2]
    private val pixels = IntArray(inputWidth * inputHeight)
    private val input: FloatBuffer = ByteBuffer.allocateDirect(4 * 3 * inputWidth * inputHeight)
        .order(ByteOrder.nativeOrder()).asFloatBuffer()
    private val output = Array(1) { FloatArray(LABELS.size) }

    fun check(bitmap: Bitmap): BeeCheckResult {
        val start = SystemClock.uptimeMillis()
        val small = bitmap.shrink()
        val full = beeScore(small)
        val c = CentreCrop.of(small.width, small.height, CROP_FRACTION)
        val crop = beeScore(Bitmap.createBitmap(small, c.x, c.y, c.width, c.height))
        return BeeCheckResult(
            verdict = BeeVerdict.fromScore(maxOf(full, crop)),
            inferenceMs = SystemClock.uptimeMillis() - start,
            fullScore = full,
            cropScore = crop,
        )
    }

    private fun beeScore(image: Bitmap): Float {
        image.scale(inputWidth, inputHeight).getPixels(pixels, 0, inputWidth, 0, 0, inputWidth, inputHeight)
        for (i in pixels.indices) {
            val p = pixels[i]
            input.put(3 * i, (p shr 16 and 0xFF) / 255f)
            input.put(3 * i + 1, (p shr 8 and 0xFF) / 255f)
            input.put(3 * i + 2, (p and 0xFF) / 255f)
        }
        interpreter.run(input.rewind(), output)
        return BeeVerdict.from(LABELS.zip(output[0].toList()).toMap()).beeScore
    }

    override fun close() = interpreter.close()

    /** The model resizes to its own input (e.g. 224 px) anyway; shrinking first saves work. */
    private fun Bitmap.shrink(): Bitmap {
        val longSide = maxOf(width, height)
        if (longSide <= MAX_INPUT_SIDE) return this
        val ratio = MAX_INPUT_SIDE.toFloat() / longSide
        return scale((width * ratio).toInt().coerceAtLeast(1), (height * ratio).toInt().coerceAtLeast(1))
    }

    companion object {
        const val MODEL_FILE = "bee_check.tflite"
        /** labels.txt inside the model. */
        val LABELS = listOf("bees", "no_bees")
        const val CROP_FRACTION = 0.6f
        private const val MAX_INPUT_SIDE = 448
        private const val THREADS = 2

        /** Returns null if the model asset is missing or cannot be loaded. */
        fun create(context: Context): BeeChecker? = runCatching {
            val model = context.assets.openFd(MODEL_FILE).use { fd ->
                FileInputStream(fd.fileDescriptor).channel.use { ch ->
                    ch.map(FileChannel.MapMode.READ_ONLY, fd.startOffset, fd.declaredLength)
                }
            }
            val interpreter = Interpreter(model, Interpreter.Options().setNumThreads(THREADS))
            if (interpreter.getInputTensor(0).dataType() != DataType.FLOAT32) {
                interpreter.close()
                error("$MODEL_FILE: float input expected")
            }
            BeeChecker(interpreter)
        }.getOrNull()
    }
}
