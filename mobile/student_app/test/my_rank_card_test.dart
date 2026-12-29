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
    Widget app(List<Map<String, dynamic>> s, [Map<String, dynamic>? season]) => MaterialApp(
          home: Scaffold(
            body: SingleChildScrollView(
              child: SizedBox(
                width: 320,
                child: MyRankCard(season: season, summaries: s, onOpen: (id) => opened = id, onAll: () {}),
              ),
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

    await tester.pumpWidget(app(p.examSummaries, {
      'active': true, 'rank': 12, 'total': 340,
      'points': 200.5, 'exam_count': 3, 'points_to_next': 35,
      'extra': [<String, dynamic>{'kind': 'subject', 'title': 'Riyaziyyat', 'unit': 'xal', 'points': 150, 'rank': 4, 'total': 90}],
    }));
    expect(find.text('Əsas reytinq'), findsOneWidget);
    expect(find.text('Ayrı imtahanlardakı yeriniz'), findsOneWidget);
    expect(find.text('#12 / 340'), findsOneWidget);
    expect(find.text('200.5 xal · 3 imtahan'), findsOneWidget);
    expect(find.textContaining('35 xal qalıb'), findsOneWidget);
    await tester.tap(find.text('Digər reytinqlər'));
    await tester.pumpAndSettle();
    expect(find.text('Fənn · 150 xal'), findsOneWidget);
    expect(find.text('#4 / 90'), findsOneWidget);

    await tester.pumpWidget(app(const [], {'active': false, 'starts_on': '2027-01-10'}));
    expect(find.textContaining('10 yanvar 2027'), findsOneWidget);
  });
}
