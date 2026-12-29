import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:student_app/core/models.dart';
import 'package:student_app/features/home/my_rank_card.dart';

void main() {
  testWidgets('shows own rank and opens the result', (tester) async {
    final p = StudentProfile.fromJson({
      'account': <String, dynamic>{},
      'exam_summaries': [
        <String, dynamic>{'exam_id': 7, 'exam_title': 'Sınaq', 'rank': 5, 'total_participants': 120},
        <String, dynamic>{'exam_id': 8, 'exam_title': 'Gözləyən', 'rank': null, 'total_participants': 10},
      ],
    });
    int? opened;
    Widget app(List<Map<String, dynamic>> s) => MaterialApp(
          home: Scaffold(
            body: SizedBox(
              width: 320,
              child: MyRankCard(summaries: s, onOpen: (id) => opened = id, onAll: () {}),
            ),
          ),
        );

    await tester.pumpWidget(app(p.examSummaries));
    expect(find.text('Yer: 5 / 120 iştirakçı'), findsOneWidget);
    expect(find.text('Top 5%'), findsOneWidget);
    expect(find.text('Gözləyən'), findsNothing);
    await tester.tap(find.text('Sınaq'));
    expect(opened, 7);

    await tester.pumpWidget(app(const []));
    expect(find.textContaining('burada görünəcək'), findsOneWidget);
  });
}
