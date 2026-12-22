/// Pure Dart RSA NOPADDING + AES-128-CBC (PKCS7) crypto & EX JSON helpers matching `tplinkrouterc6u`.
library;

import 'dart:convert';
import 'dart:math';
import 'dart:typed_data';

import 'package:pointycastle/export.dart';

class TpLinkExCrypto {
  TpLinkExCrypto({
    Uint8List? aesKey,
    Uint8List? aesIv,
  })  : aesKey = aesKey ?? _randomAsciiBytes(16),
        aesIv = aesIv ?? _randomAsciiBytes(16);

  final Uint8List aesKey;
  final Uint8List aesIv;

  static Uint8List _randomAsciiBytes(int length) {
    const digits = '0123456789';
    final rng = Random.secure();
    return Uint8List.fromList(
      List<int>.generate(length, (_) => digits.codeUnitAt(rng.nextInt(digits.length))),
    );
  }

  String get keyString => utf8.decode(aesKey);
  String get ivString => utf8.decode(aesIv);

  /// AES-128-CBC PKCS7 encrypt -> Base64 string.
  String aesEncrypt(String plaintext) {
    final input = Uint8List.fromList(utf8.encode(plaintext));
    final cipher = PaddedBlockCipherImpl(
      PKCS7Padding(),
      CBCBlockCipher(AESEngine()),
    );
    cipher.init(
      true,
      PaddedBlockCipherParameters<ParametersWithIV<KeyParameter>, Null>(
        ParametersWithIV<KeyParameter>(KeyParameter(aesKey), aesIv),
        null,
      ),
    );
    return base64Encode(cipher.process(input));
  }

  /// Base64 -> AES-128-CBC PKCS7 decrypt with `allowMalformed: true` (0xA0 safe).
  String aesDecrypt(String b64Ciphertext) {
    final raw = base64Decode(b64Ciphertext.trim());
    final cipher = PaddedBlockCipherImpl(
      PKCS7Padding(),
      CBCBlockCipher(AESEngine()),
    );
    cipher.init(
      false,
      PaddedBlockCipherParameters<ParametersWithIV<KeyParameter>, Null>(
        ParametersWithIV<KeyParameter>(KeyParameter(aesKey), aesIv),
        null,
      ),
    );
    final plain = cipher.process(raw);
    return utf8.decode(plain, allowMalformed: true);
  }

  /// Raw RSA NOPADDING encryption matching `EncryptionWrapperMR.get_signature()` in `tplinkrouterc6u`.
  static String rsaEncryptNoPaddingHex(String plaintext, String nnHex, String eeHex) {
    final n = BigInt.parse(nnHex.trim(), radix: 16);
    final e = BigInt.parse(eeHex.trim(), radix: 16);
    final rsaByteLen = nnHex.trim().length ~/ 2;
    final bytes = utf8.encode(plaintext);
    final buf = StringBuffer();

    for (var pos = 0; pos < bytes.length; pos += rsaByteLen) {
      final end = (pos + rsaByteLen < bytes.length) ? pos + rsaByteLen : bytes.length;
      final chunk = Uint8List(rsaByteLen);
      chunk.setRange(0, end - pos, bytes, pos); // right-padded with 0x00 bytes
      var em = BigInt.zero;
      for (final b in chunk) {
        em = (em << 8) | BigInt.from(b);
      }
      final m = em.modPow(e, n);
      buf.write(m.toRadixString(16).padLeft(rsaByteLen * 2, '0'));
    }
    return buf.toString();
  }

  /// Builds exact TP-Link EX `sign=` hex string (`key=...&iv=...&h=...&s=...` on login, `h=...&s=...` otherwise).
  String buildSignature({
    required int seqPlusLen,
    required bool isLogin,
    required String hash,
    required String nnHex,
    required String eeHex,
  }) {
    final payload = isLogin
        ? 'key=$keyString&iv=$ivString&h=$hash&s=$seqPlusLen'
        : 'h=$hash&s=$seqPlusLen';
    return rsaEncryptNoPaddingHex(payload, nnHex, eeHex);
  }
}

/// Formats key-value pairs as safe EX JSON attributes: `["key":"escaped_val"]`.
List<String> formatExAttrs(Map<String, String> attrs) {
  return attrs.entries
      .map((e) => '${jsonEncode(e.key)}:${jsonEncode(e.value)}')
      .toList(growable: false);
}

/// Normalizes TP-Link `req_act` response slots (`[dict]`, `[[dict, dict]]`, `[null]`).
List<Map<String, dynamic>> normalizeActValues(Object? raw) {
  if (raw == null) return const [];
  final out = <Map<String, dynamic>>[];

  void walk(Object? item) {
    if (item == null) return;
    if (item is Map) {
      out.add(item.map((k, v) => MapEntry(k.toString(), v)));
      return;
    }
    if (item is List) {
      for (final sub in item) {
        walk(sub);
      }
    }
  }

  walk(raw);
  return out;
}

/// Converts a LTE hex bitmask (e.g. `'5'` -> `[1, 3]`, `'4'` -> `[3]`) into sorted band numbers.
List<int> hexToBandNumbers(String lteHex) {
  final clean = lteHex.trim().replaceFirst(RegExp(r'^0x', caseSensitive: false), '');
  if (clean.isEmpty || clean.toUpperCase() == 'AUTO') return const [];
  final mask = BigInt.tryParse(clean, radix: 16);
  if (mask == null || mask <= BigInt.zero) return const [];
  final bands = <int>[];
  for (var bit = 0; bit < mask.bitLength; bit++) {
    if ((mask & (BigInt.one << bit)) != BigInt.zero) {
      bands.add(bit + 1);
    }
  }
  return bands;
}

/// Converts LTE band numbers (`[1, 3]`) into uppercase hex bitmask (`'5'`).
String bandsToHex(Iterable<int> bands) {
  var mask = BigInt.zero;
  for (final b in bands) {
    if (b >= 1) {
      mask |= (BigInt.one << (b - 1));
    }
  }
  return mask == BigInt.zero ? 'AUTO' : mask.toRadixString(16).toUpperCase();
}

class NativeBandEntry {
  const NativeBandEntry({
    required this.band,
    required this.rat,
    required this.operatorName,
    required this.plmn,
    required this.currentIsp,
  });

  final String band;
  final String rat;
  final String operatorName;
  final String plmn;
  final bool currentIsp;
}

/// Parses `DEV2_LTE_BAND_SEARCH.bandList` (`B3,STC,42001,1;N78,Mobily,42003,0`).
List<NativeBandEntry> parseBandList(String raw) {
  final out = <NativeBandEntry>[];
  for (final item in raw.split(';')) {
    final fields = item.split(',').map((s) => s.trim()).toList();
    if (fields.isEmpty || fields[0].isEmpty) continue;
    final token = fields[0].toUpperCase();
    final rat = token.startsWith('N') ? '5G' : '4G';
    out.add(NativeBandEntry(
      band: token,
      rat: rat,
      operatorName: fields.length >= 2 ? fields[1] : '',
      plmn: fields.length >= 3 ? fields[2] : '',
      currentIsp: fields.length >= 4 && fields.last == '1',
    ));
  }
  return out;
}
