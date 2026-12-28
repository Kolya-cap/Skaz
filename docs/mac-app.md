# Skaz on your Mac

Press a hotkey, speak, and paste the text wherever you like. This is a test version, so some things may not work yet. Please tell us about them, see [If something goes wrong](#if-something-goes-wrong).

You need:

- a Mac with an Apple chip (M1 or newer) and macOS 15 or later. To check, open the Apple menu > **About This Mac**;
- 3 GB of free space;
- the password of an administrator of this Mac.

## Install

1. Download the newest `Skaz-….dmg` from the [releases page](https://github.com/Kolya-cap/Skaz/releases).
2. Open the file and drag **Skaz** onto **Applications**.
3. Open Skaz from the Applications folder. macOS says **"Skaz" Not Opened**. Click **Done**, not **Move to Trash**.

   This is expected. Apple checks apps only for developers with a paid account, and Skaz has none.
4. Open **System Settings > Privacy & Security** and scroll down to **Security**. Next to the line about Skaz, click **Open Anyway**. Then click **Open Anyway** again and enter your password or use Touch ID.

   No such button? Do step 3 again: macOS shows the button for about an hour after that. [Apple has a picture of it](https://support.apple.com/en-us/102445).
5. macOS asks whether Skaz may use the microphone. Click **Allow**.
6. The Settings window opens and Skaz downloads its speech model, 1.6 GB. This happens once. When you see **✓ In use**, Skaz is ready and you can close the window.

## Dictate

1. Press <kbd>⌥ Option</kbd> <kbd>⇧ Shift</kbd> <kbd>Space</kbd> and speak. A small panel at the top of the screen shows your words.
2. Press the same keys again and wait for **✓ Copied**.
3. Paste the text with <kbd>⌘ Cmd</kbd> <kbd>V</kbd>.

<kbd>Esc</kbd> cancels. Skaz recognizes the language by itself.

Skaz has no window and no Dock icon. Look for a small ring in the menu bar at the top of the screen: there you find your last 10 texts, the microphone and **Settings…**. In Settings you can choose other keys and let Skaz start when you log in.

Your voice and your texts stay on this Mac. Skaz goes online only to download speech models.

## If something goes wrong

Click the ring in the menu bar, then **Copy diagnostics**. Paste the result into a message to the person who gave you Skaz, and add what you did and what happened. It contains your Mac model, your settings, numbers and errors, but never your texts.

| You see | Do this |
|---|---|
| Skaz has no access to the microphone | Click **Open System Settings** and turn on Skaz. Then quit Skaz and open it again. |
| Heard only silence | Click the ring > **Microphone** and pick another one. |
| ⌥⇧Space is taken | Another app uses these keys. Choose others in Settings. |
| Download failed | Check the internet and click **Download** in Settings. |

## Update

Skaz does not look for updates. You get a link when there is a new version.

1. Click the ring > **Quit Skaz**.
2. Download the new file, open it, drag **Skaz** onto **Applications** and click **Replace**.
3. Open Skaz. If macOS says **"Skaz" Not Opened**, do step 4 of [Install](#install) again.

Your settings, texts and the speech model stay.

## Remove Skaz

1. If Skaz starts when you log in, turn that off in Settings. Then click the ring > **Quit Skaz**.
2. Drag Skaz from Applications to the Trash.
3. In Finder, choose **Go > Go to Folder…** and delete these two folders:
   - `~/Library/Application Support/Skaz`: your last texts and numbers;
   - `~/.cache/huggingface`: the speech models. Other AI programs may keep models there too, so skip it if you use any.
