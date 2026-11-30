# AirBoard for Windows

Extract the full ZIP to a folder you can read. Open the `AirBoard` folder and
double-click `AirBoard.exe`. Keep the `_internal` folder alongside it. The bundle
includes Python, Qt and the verified hand model. AirBoard starts with the camera
off and reads the model locally when you start the camera.

- Draw with the mouse and choose **Pen** or **Eraser** from the toolbar.
- Use **File → Save** or **File → Open** for multi-page `.airboard` files.
  **File → Export image** saves the current page as a PNG or JPEG.
- Open **Camera preview → Start camera** to enable gesture input. A single
  thumb–index pinch and release toggles drawing. A double pinch toggles erasing
  with default settings. **Pause gestures** returns control to mouse and keyboard.
- Use **View → Full screen presentation** to present. **Esc** or **Exit
  presentation** returns to the normal window.

Settings and diagnostic logs are under `%LOCALAPPDATA%\AirBoard`. Projects and
exports are written to the paths you choose. If the camera is unavailable,
check Windows camera permission and whether another application is using it.
If the model is unavailable or modified, extract a fresh copy of the complete
package. AirBoard can still open and edit boards with the mouse.

See `THIRD-PARTY.md` and the `LICENSES` folder for component notices.
