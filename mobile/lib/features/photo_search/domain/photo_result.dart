enum PhotoStatus { match, ambiguous, insufficient, unlocated }

class PhotoCandidate {
  final String name;
  final String category;
  final String evidence;
  final String? zone;
  final int? elementId;
  final String? elementCode;
  final bool located;
  final String verificationStatus;
  final String source;
  final String attribution;

  const PhotoCandidate({
    required this.name,
    required this.category,
    required this.evidence,
    required this.zone,
    required this.elementId,
    required this.elementCode,
    required this.located,
    required this.verificationStatus,
    required this.source,
    required this.attribution,
  });

  factory PhotoCandidate.fromJson(Map<String, dynamic> data) => PhotoCandidate(
    name: data['name'] as String,
    category: data['category'] as String,
    evidence: (data['evidence'] as Map<String, dynamic>)['label'] as String,
    zone: data['zone'] as String?,
    elementId: data['element_id'] as int?,
    elementCode: data['element_code'] as String?,
    located: data['geometry'] != null && data['element_id'] != null,
    verificationStatus: data['verification_status'] as String,
    source: data['source'] as String,
    attribution: data['attribution'] as String,
  );
}

class PhotoResult {
  final PhotoStatus status;
  final List<PhotoCandidate> candidates;
  final List<String> warnings;

  const PhotoResult(this.status, this.candidates, this.warnings);

  /// Un estado desconocido del backend es un fallo de análisis, no un cierre de la app.
  static PhotoStatus _parseStatus(Object? raw) {
    final name = raw is String ? raw.toLowerCase() : '';
    for (final status in PhotoStatus.values) {
      if (status.name == name) return status;
    }
    throw FormatException('Estado de análisis desconocido: $raw');
  }

  factory PhotoResult.fromJson(Map<String, dynamic> data) => PhotoResult(
    _parseStatus(data['status']),
    (data['candidates'] as List)
        .map((item) => PhotoCandidate.fromJson(item as Map<String, dynamic>))
        .toList(),
    List<String>.from(data['warnings'] as List),
  );
}
