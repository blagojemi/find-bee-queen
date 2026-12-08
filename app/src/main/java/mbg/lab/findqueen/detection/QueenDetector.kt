package mbg.lab.findqueen.detection

import android.content.Context
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.RectF
import android.os.SystemClock
import org.tensorflow.lite.Interpreter
import java.io.Closeable
import java.io.FileInputStream
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.nio.FloatBuffer
import java.nio.channels.FileChannel

/**
 * Queen detector: a YOLOv8 model exported by Ultralytics to TFLite (tools/queen_detector),
 * single class `queen`, in assets/[MODEL_FILE].
 *
 * Plain TFLite Interpreter instead of the Task Library's ObjectDetector: the YOLO export
 * has no detection post-processing or metadata the Task Library could read, so the raw
 * output is decoded here ([YoloDecoder]). Input size and layout (NCHW or NHWC) are read
 * from the model, so a model trained at another size drops in without code changes.
 * The frame is letterboxed (scaled to fit, grey bars) exactly like in training.
 *
 * Not thread-safe: call [detect] from one thread (the camera analysis thread).
 */
class QueenDetector private constructor(
    private val interpreter: Interpreter,
    private val scoreThreshold: Float,
) : Closeable {
    private val inputShape = interpreter.getInputTensor(0).shape()
    private val channelsFirst = inputShape[1] == 3
    val inputSize = if (channelsFirst) inputShape[2] else inputShape[1]
    private val outputShape = interpreter.getOutputTensor(0).shape() // [1, 4 + classes, N]
    private val candidates = outputShape[2]

    // Reused for every frame: nothing big is allocated per frame.
    private val inputBitmap = Bitmap.createBitmap(inputSize, inputSize, Bitmap.Config.ARGB_8888)
    private val canvas = Canvas(inputBitmap)
    private val paint = Paint(Paint.FILTER_BITMAP_FLAG)
    private val pixels = IntArray(inputSize * inputSize)
    private val input: FloatBuffer = ByteBuffer.allocateDirect(4 * 3 * inputSize * inputSize)
        .order(ByteOrder.nativeOrder()).asFloatBuffer()
    private val outputBuffer = ByteBuffer.allocateDirect(4 * outputShape[1] * candidates).order(ByteOrder.nativeOrder())
    private val output = FloatArray(outputShape[1] * candidates)

    /** Runs the detector on an upright frame; boxes are in that frame's pixels. */
    fun detect(bitmap: Bitmap): FrameResult {
        val start = SystemClock.uptimeMillis()
        val lb = Letterbox.fit(bitmap.width, bitmap.height, inputSize)
        canvas.drawColor(GREY)
        canvas.drawBitmap(
            bitmap, null,
            RectF(lb.padX, lb.padY, lb.padX + bitmap.width * lb.scale, lb.padY + bitmap.height * lb.scale),
            paint,
        )
        inputBitmap.getPixels(pixels, 0, inputSize, 0, 0, inputSize, inputSize)
        fillInput()
        outputBuffer.rewind()
        interpreter.run(input.rewind(), outputBuffer)
        outputBuffer.rewind()
        outputBuffer.asFloatBuffer().get(output)
        val boxes = YoloDecoder.decode(
            output, candidates, classIndex = 0, scoreThreshold = scoreThreshold, letterbox = lb,
            imageWidth = bitmap.width, imageHeight = bitmap.height,
        )
        return FrameResult(
            detections = boxes.map { Detection(LABEL, it.score, RectF(it.left, it.top, it.right, it.bottom)) },
            imageWidth = bitmap.width,
            imageHeight = bitmap.height,
            inferenceMs = SystemClock.uptimeMillis() - start,
        )
    }

    private fun fillInput() {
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
    }

    override fun close() = interpreter.close()

    companion object {
        const val MODEL_FILE = "queen_detector.tflite"
        const val LABEL = "queen"
        /**
         * Lowest score returned. These are not shown directly: QueenTracker starts a candidate
         * only at QueenTracker.START_SCORE (0.40; v2 at 960 px on held-out video: ~71 % of queens,
         * ~1 false box per 90 frames) and uses weaker boxes only to keep following her.
         */
        const val SCORE_THRESHOLD = 0.25f
        /** The two big Cortex-A77 cores of the reference phone plus two little ones. */
        const val THREADS = 4
        private val GREY = Color.rgb(114, 114, 114) // Ultralytics letterbox colour

        /** Returns null if the model asset is missing or cannot be loaded. */
        fun create(context: Context, scoreThreshold: Float = SCORE_THRESHOLD): QueenDetector? = runCatching {
            val model = context.assets.openFd(MODEL_FILE).use { fd ->
                FileInputStream(fd.fileDescriptor).channel.use { ch ->
                    ch.map(FileChannel.MapMode.READ_ONLY, fd.startOffset, fd.declaredLength)
                }
            }
            val interpreter = Interpreter(model, Interpreter.Options().setNumThreads(THREADS))
            QueenDetector(interpreter, scoreThreshold)
        }.getOrNull()
    }
}
