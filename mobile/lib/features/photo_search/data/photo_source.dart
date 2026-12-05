import 'package:flutter/foundation.dart';
import 'package:image_picker/image_picker.dart';

const maxPhotoBytes = 8 * 1024 * 1024;

class PhotoSelectionException implements Exception {
  final String message;
  const PhotoSelectionException(this.message);
}

class GalleryPhotoSource {
  final ImagePicker _picker;
  GalleryPhotoSource([ImagePicker? picker]) : _picker = picker ?? ImagePicker();

  Future<Uint8List?> pick() async => _read(
    await _picker.pickImage(
      source: ImageSource.gallery,
      requestFullMetadata: false,
    ),
  );

  Future<Uint8List?> recover() async {
    if (kIsWeb || defaultTargetPlatform != TargetPlatform.android) return null;
    final data = await _picker.retrieveLostData();
    if (data.exception != null) throw data.exception!;
    return _read(data.files?.firstOrNull);
  }

  Future<Uint8List?> _read(XFile? file) async {
    if (file == null) return null;
    if (await file.length() > maxPhotoBytes) {
      throw const PhotoSelectionException(
        'La fotografía supera el límite de 8 MiB.',
      );
    }
    return file.readAsBytes();
  }
}
