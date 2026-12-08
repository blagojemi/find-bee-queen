package mbg.lab.findqueen.camera

/**
 * Analysis frame size the user can pick in Settings (4:3, landscape sensor order; the camera
 * picks the closest size it has, lower first). Bigger frames show the queen with more pixels
 * but take longer to convert and use more battery. The queen detector letterboxes every frame
 * into its own input (960 px for v2), so above that it gains nothing yet.
 * Pure Kotlin so the stored-value handling can be unit-tested.
 */
enum class CameraResolution(val label: String, val width: Int, val height: Int, val hint: String) {
    LOW("Low", 640, 480, "fastest, queen only ~20–30 px"),
    MEDIUM("Medium", 960, 720, "faster"),
    HIGH("High", 1280, 960, "more detail"),
    HIGHEST("Highest", 1920, 1440, "default: most detail, slowest");

    val sizeText: String get() = "$width × $height"

    companion object {
        /** Most detail by default (user decision 2026-11-30); the last choice is remembered. */
        val DEFAULT = HIGHEST

        /** The stored name back to a level; unknown or missing values give [DEFAULT]. */
        fun fromKey(key: String?): CameraResolution = entries.firstOrNull { it.name == key } ?: DEFAULT
    }
}
