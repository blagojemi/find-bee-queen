package lab.mgb.findqueen.camera

import androidx.camera.core.CameraSelector
import androidx.camera.core.ImageAnalysis
import androidx.camera.core.ImageCapture
import androidx.camera.core.Preview
import androidx.camera.core.resolutionselector.AspectRatioStrategy
import androidx.camera.core.resolutionselector.ResolutionSelector
import androidx.camera.core.resolutionselector.ResolutionStrategy
import androidx.camera.lifecycle.ProcessCameraProvider
import androidx.camera.view.PreviewView
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.viewinterop.AndroidView
import androidx.core.content.ContextCompat
import android.util.Size
import androidx.lifecycle.compose.LocalLifecycleOwner
import java.util.concurrent.Executors

/**
 * Analysis frames of the chosen [CameraResolution] (4:3 like the preview, so boxes map 1:1
 * onto it): the queen is only ~5 % of the frame wide, at 640 x 480 that is 20-30 px. The bee
 * check shrinks the frame to 448 px anyway; only the queen detector uses the extra detail.
 */
private fun analysisResolution(resolution: CameraResolution) = ResolutionSelector.Builder()
    .setAspectRatioStrategy(AspectRatioStrategy.RATIO_4_3_FALLBACK_AUTO_STRATEGY)
    .setResolutionStrategy(
        ResolutionStrategy(
            Size(resolution.width, resolution.height),
            ResolutionStrategy.FALLBACK_RULE_CLOSEST_LOWER_THEN_HIGHER,
        ),
    )
    .build()

/**
 * Back-camera preview with an optional frame analyzer and an optional still-capture
 * use case, all bound to the same lifecycle. [onBound] runs once the camera is bound
 * and still captures can be taken.
 */
@Composable
fun CameraPreview(
    analyzer: ImageAnalysis.Analyzer?,
    modifier: Modifier = Modifier,
    resolution: CameraResolution = CameraResolution.DEFAULT,
    imageCapture: ImageCapture? = null,
    onBound: () -> Unit = {},
) {
    val context = LocalContext.current
    val lifecycleOwner = LocalLifecycleOwner.current
    val previewView = remember {
        // FIT_CENTER: the whole analysed frame is on screen (bars above and below on a tall
        // phone), so every queen box the detector finds can be shown. FILL_CENTER would cut
        // ~20 % off each side of the 4:3 frame on a 20:9 screen. DetectionOverlay maps to match.
        PreviewView(context).apply { scaleType = PreviewView.ScaleType.FIT_CENTER }
    }
    val executor = remember { Executors.newSingleThreadExecutor() }

    // Declared first so it is disposed last, after the camera has been unbound.
    DisposableEffect(Unit) {
        onDispose { executor.shutdown() }
    }

    DisposableEffect(lifecycleOwner, analyzer, imageCapture, resolution) {
        val providerFuture = ProcessCameraProvider.getInstance(context)
        providerFuture.addListener({
            val provider = providerFuture.get()
            val preview = Preview.Builder().build().also {
                it.surfaceProvider = previewView.surfaceProvider
            }
            val useCases = buildList {
                add(preview)
                if (analyzer != null) {
                    add(
                        ImageAnalysis.Builder()
                            .setResolutionSelector(analysisResolution(resolution))
                            .setBackpressureStrategy(ImageAnalysis.STRATEGY_KEEP_ONLY_LATEST)
                            .setOutputImageFormat(ImageAnalysis.OUTPUT_IMAGE_FORMAT_RGBA_8888)
                            .build()
                            .also { it.setAnalyzer(executor, analyzer) },
                    )
                }
                if (imageCapture != null) add(imageCapture)
            }
            provider.unbindAll()
            provider.bindToLifecycle(
                lifecycleOwner,
                CameraSelector.DEFAULT_BACK_CAMERA,
                *useCases.toTypedArray(),
            )
            onBound()
        }, ContextCompat.getMainExecutor(context))

        onDispose {
            if (providerFuture.isDone) providerFuture.get().unbindAll()
        }
    }

    AndroidView(factory = { previewView }, modifier = modifier)
}
