package mbg.lab.findqueen.ui

import androidx.compose.foundation.Canvas
import androidx.compose.ui.Modifier
import androidx.compose.runtime.Composable
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.nativeCanvas
import androidx.compose.ui.unit.dp
import mbg.lab.findqueen.detection.FrameResult
import mbg.lab.findqueen.detection.OverlayMapper

private val QueenColor = Color(0xFFFFB300)

@Composable
fun DetectionOverlay(result: FrameResult?, modifier: Modifier = Modifier) {
    Canvas(modifier) {
        if (result == null) return@Canvas
        val mapper = OverlayMapper(result.imageWidth, result.imageHeight, size.width, size.height, fill = false)
        val textPaint = android.graphics.Paint().apply {
            color = android.graphics.Color.BLACK
            textSize = 18.dp.toPx()
            isAntiAlias = true
        }
        for (detection in result.detections) {
            val (left, top, right, bottom) = mapper.map(detection.box)
            drawRect(
                color = QueenColor,
                topLeft = Offset(left, top),
                size = Size(right - left, bottom - top),
                // Dashed: missed by the latest check, kept briefly so the box doesn't blink.
                style = Stroke(
                    width = 5.dp.toPx(),
                    pathEffect = if (detection.fresh) null else PathEffect.dashPathEffect(floatArrayOf(16.dp.toPx(), 10.dp.toPx())),
                ),
            )
            val label = "Queen ${(detection.score * 100).toInt()}%"
            val labelHeight = textPaint.textSize + 8.dp.toPx()
            val labelWidth = textPaint.measureText(label) + 12.dp.toPx()
            // Keep the label on screen: shift it left at the right edge, below the box at the top.
            val labelX = left.coerceAtMost(size.width - labelWidth).coerceAtLeast(0f)
            val labelY = if (top - labelHeight >= 0f) top - labelHeight else bottom
            drawRect(
                color = QueenColor,
                topLeft = Offset(labelX, labelY),
                size = Size(labelWidth, labelHeight),
            )
            drawContext.canvas.nativeCanvas.drawText(
                label,
                labelX + 6.dp.toPx(),
                labelY + labelHeight - 4.dp.toPx() - textPaint.descent(),
                textPaint,
            )
        }
    }
}
