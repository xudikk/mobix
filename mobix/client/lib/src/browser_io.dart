import 'dart:typed_data';

void browserTitle(String title) {}
void browserResize(double width, double height) {}
bool browserOpen(String url) => false;
void browserStopped() {}
Future<Uint8List> browserFetch(String url) => throw UnsupportedError('Only in a browser');
