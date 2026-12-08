package mbg.lab.findqueen.detection

import android.content.Context
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.Rect
import android.graphics.RectF
import mbg.lab.findqueen.analysis.QueenCrop
import org.tensorflow.lite.Interpreter
import java.io.Closeable
import java.io.FileInputStream
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.nio.FloatBuffer
import java.nio.channels.FileChannel
import kotlin.math.roundToInt

/**
 * Second stage of the queen check: looks at each detector box on a crop of the full camera
 * frame ([QueenCrop]) and says how likely it is the queen. The detector sees the frame at
 * 960 px, where drones and big workers look like her; on the crop her pointed abdomen tip
 * shows (phone test 2026-11-30). YOLOv8n-cls from tools/queen_detector/train_crop_classifier.py,
 * classes not_queen / queen, input read from the model, pixels 0..1 like in training.
 *
 * Not thread-safe: call from one thread (the camera analysis thread).
 */
class QueenClassifier private constructor(private val interpreter: Interpreter) : Closeable {
    private val inputShape = interpreter.getInputTensor(0).shape()
    private val channelsFirst = inputShape[1] == 3
    val inputSize = if (channelsFirst) inputShape[2] else inputShape[1]

    private val cropBitmap = Bitmap.createBitmap(inputSize, inputSize, Bitmap.Config.ARGB_8888)
    private val canvas = Canvas(cropBitmap)
    private val paint = Paint(Paint.FILTER_BITMAP_FLAG)
    private val pixels = IntArray(inputSize * inputSize)
    private val input: FloatBuffer = ByteBuffer.allocateDirect(4 * 3 * inputSize * inputSize)
        .order(ByteOrder.nativeOrder()).asFloatBuffer()
    private val output = Array(1) { FloatArray(2) }

    /** Probability 0..1 that [box] (in [frame] pixels) is the queen. */
    fun queenProbability(frame: Bitmap, box: RectF): Float {
        val c = QueenCrop.of(box.left, box.top, box.right, box.bottom, frame.width, frame.height, inputSize)
            ?: return 0f
        canvas.drawColor(Color.BLACK)
        canvas.drawBitmap(
            frame,
            Rect(c.srcLeft.roundToInt(), c.srcTop.roundToInt(), c.srcRight.roundToInt(), c.srcBottom.roundToInt()),
            RectF(c.dstLeft, c.dstTop, c.dstRight, c.dstBottom),
            paint,
        )
        cropBitmap.getPixels(pixels, 0, inputSize, 0, 0, inputSize, inputSize)
        input.rewind()
        val n = inputSize * inputSize
        if (channelsFirst) {
            for (i in 0 until n) input.put(i, (pixels[i] shr 16 and 0xFF) / 255f)
            for (i in 0 until n) input.put(n + i, (pixels[i] shr 8 and 0xFF) / 255f)
            for (i in 0 until n) input.put(2 * n + i, (pixels[i] and 0xFF) / 255f)
        } else {
            for (i in 0 until n) {
                val p = pixels[i]
                input.put(3 * i, (p shr 16 and 0xFF) / 255f)
                input.put(3 * i + 1, (p shr 8 and 0xFF) / 255f)
                input.put(3 * i + 2, (p and 0xFF) / 255f)
            }
        }
        interpreter.run(input.rewind(), output)
        return output[0][QUEEN_INDEX]
    }

    override fun close() = interpreter.close()

    companion object {
        const val MODEL_FILE = "queen_classifier.tflite"
        /** Class order of the training folders: not_queen, queen. */
        private const val QUEEN_INDEX = 1
        /**
         * Boxes below this are dropped before QueenTracker. crop_clean (open-licence data only) on
         * held-out videos, crops shrunk to phone detail (queen 50 / 75 / 100 px): keeps 87 / 96 / 97 %
         * of queens, drops 73 / 62 / 44 % of look-alikes. 0.5 rather than 0.7, which loses 17 % of
         * 50 px queens.
         */
        const val THRESHOLD = 0.5f
        const val THREADS = 2

        /** Returns null if the model asset is missing or cannot be loaded: boxes then pass unchecked. */
        fun create(context: Context): QueenClassifier? = runCatching {
            val model = context.assets.openFd(MODEL_FILE).use { fd ->
                FileInputStream(fd.fileDescriptor).channel.use { ch ->
                    ch.map(FileChannel.MapMode.READ_ONLY, fd.startOffset, fd.declaredLength)
                }
            }
            QueenClassifier(Interpreter(model, Interpreter.Options().setNumThreads(THREADS)))
        }.getOrNull()
    }
}
