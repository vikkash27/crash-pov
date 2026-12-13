"""Offline controls for public building-number hints. No case photos or network."""
import subprocess
import unittest
from unittest.mock import patch

from PIL import Image

import frontage


def row(number='439', street='Example St', **overrides):
    values = dict(address=f'{number} {street}, Exampleton, FL 32301', complete=True,
                  source='US DOT National Address Database')
    return {**values, **overrides}


def word(text, x=120, y=25, w=45, h=25, confidence=96, line=1):
    return f'5\t1\t1\t1\t{line}\t1\t{x}\t{y}\t{w}\t{h}\t{confidence}\t{text}\n'.encode()


class FrontageTests(unittest.TestCase):
    def setUp(self):
        self.image = Image.new('L', (1000, 500))
        self.which = self.enterContext(patch('frontage.shutil.which', return_value='/opt/tesseract'))
        self.run = self.enterContext(patch('frontage.subprocess.run'))
        self.run.return_value.stdout = word('439')

    def test_returns_only_number_candidate_and_native_box(self):
        self.run.return_value.stdout = word('unrelated', line=2) + word('439')
        self.assertEqual(frontage.match(self.image, [row(), row()]), [
            dict(address=row()['address'], matched_number='439', box=[120, 85, 165, 110])])
        kwargs = self.run.call_args.kwargs
        self.assertIn('stdin', self.run.call_args.args[0])
        self.assertEqual(kwargs['stderr'], subprocess.DEVNULL)
        self.assertLessEqual(kwargs['timeout'], 1.5)
        self.assertEqual(kwargs['env']['OMP_THREAD_LIMIT'], '1')
        self.assertNotIn('GOOGLE_PLACES_API_KEY', kwargs['env'])
        self.assertNotIn('439', self.run.call_args.args[0])

    def test_resize_and_crop_native_box(self):
        image = Image.new('L', (5120, 2000))
        self.assertEqual(frontage.match(image, [row()])[0]['box'], [240, 290, 330, 340])

    def test_ambiguous_or_unapproved_records_never_reach_ocr(self):
        for records in [[], [row(), row(street='Different St')], [row(source='Google Places')],
                        [row(source=None)], [row(complete=False)], [row('439A')],
                        [row('439-441')], [row('9')], [None, {}, row(source=[])]]:
            self.assertEqual(frontage.match(self.image, records), [])
        self.run.assert_not_called()

    def test_unrelated_low_confidence_and_clipped_tokens_rejected(self):
        for token in [word('1439'), word('0439'), word('$439'), word('439A'),
                      word('439', confidence=87), word('439', confidence='nan'),
                      word('439', x=997), word('439', y=278), word('439', w=8),
                      word('439', x='bad'), word('439', h=8), b'not TSV',
                      word('439') + word('439', line=2), word('439') + word('ABC'),
                      word('unit') + word('439'), word('439') + word('Example') + word('Road')]:
            self.run.return_value.stdout = token
            self.assertEqual(frontage.match(self.image, [row()]), [])

    def test_short_number_requires_full_street_on_same_line(self):
        self.run.return_value.stdout = word('42', w=33)
        self.assertEqual(frontage.match(self.image, [row('42')]), [])
        self.run.return_value.stdout += word('EXAMPLE') + word('ST.')
        self.assertEqual(frontage.match(self.image, [row('42')])[0]['matched_number'], '42')

    def test_year_like_number_requires_full_high_confidence_street(self):
        for number in ('1900', '1999', '2025', '2099'):
            for street, suffix in [('North Example Street', 'ST.'),
                                   ('North Example St', 'Street'),
                                   ('North Example Ave.', 'AVENUE')]:
                with self.subTest(number=number, street=street):
                    public = row(number, street)
                    self.run.return_value.stdout = word(number)
                    self.assertEqual(frontage.match(self.image, [public]), [])
                    self.run.return_value.stdout += (
                        word('North', x=180) + word('EXAMPLE', x=240) + word(suffix, x=300))
                    self.assertEqual(frontage.match(self.image, [public]), [
                        dict(address=public['address'], matched_number=number,
                             matched_street=street, box=[120, 85, 165, 110])])

    def test_years_do_not_match_weak_ambiguous_or_partial_street_lines(self):
        public = row('2025', 'Example Street')
        for following in [word('Example'), word('ST'), word('Example') + word('RD'),
                          word('Example') + word('Street', line=2),
                          word('Example', confidence=87) + word('ST'),
                          word('Example') + word('Street', confidence='nan'),
                          word('Example') + word('Street', x=998),
                          word('Example') + word('Street') + word('Festival')]:
            self.run.return_value.stdout = word('2025') + following
            self.assertEqual(frontage.match(self.image, [public]), [])
        self.run.return_value.stdout = word('2025') + word('Example') + word('Street')
        self.assertEqual(frontage.match(self.image, [public, row('2025', 'Other Street')]), [])

    def test_only_street_suffix_is_expanded_and_year_range_is_inclusive(self):
        self.run.return_value.stdout = word('2025') + word('Street') + word('John') + word('RD')
        self.assertEqual(frontage.match(self.image, [row('2025', 'St John Road')]), [])
        for number in ('1899', '2100'):
            self.run.return_value.stdout = word(number)
            self.assertEqual(frontage.match(self.image, [row(number)])[0]['matched_number'], number)

    def test_public_domains_only_and_at_most_five_hints(self):
        sources = ['US DOT National Address Database', 'DataSF Enterprise Addressing System',
                   'LA County CAMS', '© OpenStreetMap contributors via Photon']
        rows = [row(str(431 + i), source=sources[i % 4]) for i in range(7)]
        self.run.return_value.stdout = b''.join(
            word(str(431 + i), x=20+90*i, line=i+1) for i in range(7))
        hints = frontage.match(self.image, rows)
        self.assertEqual(len(hints), 5)
        self.assertTrue(all(set(h) == {'address', 'matched_number', 'box'} for h in hints))

    def test_unavailable_busy_timeout_and_recovery(self):
        self.which.return_value = None
        self.assertEqual(frontage.match(self.image, [row()]), [])
        self.which.return_value = '/opt/tesseract'
        with frontage._SLOT:
            self.assertEqual(frontage.match(self.image, [row()]), [])
        self.run.assert_not_called()
        for error in [FileNotFoundError(), subprocess.TimeoutExpired('tesseract', 1.5),
                      subprocess.CalledProcessError(1, 'tesseract')]:
            self.run.side_effect = error
            self.assertEqual(frontage.match(self.image, [row()]), [])
        self.run.side_effect = None
        self.assertEqual(len(frontage.match(self.image, [row()])), 1)


if __name__ == '__main__':
    unittest.main()
