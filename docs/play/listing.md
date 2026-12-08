# Google Play listing (draft)

## App name (max 30)
Find Queen: queen bee finder

## Short description (max 80)
Point the camera at a hive frame and the app marks the queen bee. Works offline.

## Full description (max 4000)
Find Queen helps beekeepers spot the queen bee faster during hive inspections.

Hold the phone over a comb frame and press Start. The app checks the live camera picture
several times a second:
• Bees found: the border turns green and it starts looking for the queen.
• Queen found: a box is drawn around her, the border turns amber and the phone vibrates.

Everything runs on the phone. No internet connection, account or upload is needed, so it works
in an apiary without signal.

This is an early beta. The queen detector is still learning: it can miss a queen, especially a
dark one in a crowded frame, and it can mistake a drone or a large worker for her. Use it as a
helper, not as proof that a colony is queenless.

Tips
• Hold the phone 20–40 cm above the frame, steady, in good light.
• Settings (⋯ next to Start): camera resolution. Highest finds small queens best but is slowest.

Free and open source, non-commercial: https://github.com/blagojemi/find-bee-queen
Training data credits: https://github.com/blagojemi/find-bee-queen/blob/main/CREDITS.md
Screenshots show footage by Weekend Beekeeper and world of bees (YouTube, CC BY).

## Category
Tools (alternative: Education)

## Tags / contact
- Contact email: (fill in the Play Console; it is shown publicly)
- Website: https://github.com/blagojemi/find-bee-queen
- Privacy policy: https://github.com/blagojemi/find-bee-queen/blob/main/PRIVACY.md

## Data safety form
- Does the app collect or share any of the required user data types? **No.**
- Camera frames are processed on the device only and never leave it (no internet permission).
- Optional debug log stays in app-private storage on the device.

## Content rating questionnaire
Category "Utility, productivity, communication or other": no violence, no user-generated content,
no sharing of location, no purchases, no ads. Expected rating: Everyone / PEGI 3.

## Target audience
18+ (beekeepers). Not designed for children.

## Ads
No ads.

## Release notes (beta 0.1.0)
First test version: live bee check and queen detection with a second check that confirms each
queen before showing her.

## Graphics (this folder)
- `icon-512.png`: app icon, 512×512.
- `feature-1024x500.png`: feature graphic.
- `phone-1.png` … `phone-4.png`: phone screenshots, 1200×2400 (the emulator's 1080×2400 padded to
  Play's 2:1 limit). Start, Settings, scanning, queen found.

The camera pictures in `feature-1024x500.png`, `phone-3.png` and `phone-4.png` come from CC BY
videos; keep the credit line in the full description:
"Screenshots show footage by Weekend Beekeeper and world of bees (YouTube, CC BY)."
