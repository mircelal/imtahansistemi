import 'package:flutter_test/flutter_test.dart';
import 'package:student_app/features/results/stats_widgets.dart';

void main() {
  test('top percent follows rank', () {
    expect(topPercent(1, 100), 1);
    expect(topPercent(1, 500), 1);
    expect(topPercent(7, 100), 7);
    expect(topPercent(5, 120), 5);
    expect(topPercent(100, 100), 100);
    expect(topPercent(null, 100), isNull);
    expect(topPercent(1, 0), isNull);
  });
}
