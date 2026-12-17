// Keep the original decimal digits. Binary doubles are only a range check.
class SheetDecimal {
  SheetDecimal(this.negative, this.digits, this.exponent);
  final bool negative;
  final String digits;
  final int exponent;
  int get order => digits.length - 1 + exponent;
  static final _number = RegExp(
      r'^([+-]?)([0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE]([+-]?[0-9]{1,4}))?$');
  static final _zeros = RegExp('^0+');

  static SheetDecimal? parse(String s) {
    if (s.length > 128) return null;
    final m = _number.firstMatch(s);
    if (m == null) return null;
    final n = double.tryParse(s);
    if (n == null || !n.isFinite) return null;
    final parts = m[2]!.split('.');
    final exponent =
        int.parse(m[3] ?? '0') - (parts.length == 2 ? parts.last.length : 0);
    final digits = parts.join().replaceFirst(_zeros, '');
    if (digits.isNotEmpty && n == 0) return null;
    final d = SheetDecimal(m[1] == '-' && digits.isNotEmpty,
        digits.isEmpty ? '0' : digits, exponent);
    return d.order.abs() <= 324 ? d : null;
  }

  // Magnitude in integer multiples of 10^place, rounded half away from zero.
  String at(int place) {
    final count = digits.length + exponent - place;
    if (count < 0 || digits == '0') return '0';
    if (count >= digits.length) return digits.padRight(count, '0');
    final head = count == 0 ? '0' : digits.substring(0, count);
    if (digits.codeUnitAt(count) < 53) return head;
    return (BigInt.parse(head, radix: 10) + BigInt.one).toString();
  }
}
