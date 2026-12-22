// Which system the client runs on. `Platform` throws in a browser, so everything asks here.

import 'dart:io';

import 'package:flutter/foundation.dart';

final bool isAndroid = !kIsWeb && Platform.isAndroid;
final bool isWindows = !kIsWeb && Platform.isWindows;
final bool isMacOS = !kIsWeb && Platform.isMacOS;
final bool isPhone = !kIsWeb && (Platform.isAndroid || Platform.isIOS);

/// A window of our own on a computer (not the browser's).
final bool isDesktop = !kIsWeb && (Platform.isLinux || Platform.isWindows || Platform.isMacOS);

/// "windows", "macos", "linux", "android": in a browser, the system the browser runs on.
String get systemName => kIsWeb ? defaultTargetPlatform.name.toLowerCase() : Platform.operatingSystem;
