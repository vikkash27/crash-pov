from unittest import TestCase
from unittest.mock import patch, Mock
import requests

import westkite


class PropertyCheck(TestCase):
    address = "500 Howard St, San Francisco, CA 94105"
    valid = dict(title='500 Howard Street · San Francisco · APN 1234',
                 state='CA',city='San Francisco',match='address',exact=True,reason='exact',
                 url='https://app.westkite.com/properties/abc-123')

    def test_exact(self):
        self.assertEqual(westkite._match(self.address,[self.valid]),self.valid['url'])

    def test_reject_nearest_city_mismatch_and_owner_matches(self):
        for change in [dict(title='500 Howard Ct'),dict(title='501 Howard St'),dict(state='NY'),
                       dict(city='Oakland'),dict(reason='geocoded'),dict(match='owner'),dict(exact=False),
                       dict(nearest=True),dict(url='https://example.org'),dict(url='javascript:alert()')]:
            self.assertIsNone(westkite._match(self.address,[self.valid | change]))

    def test_multiple_exact_properties(self):
        self.assertIsNone(westkite._match(self.address,[self.valid,self.valid | dict(url=self.valid['url']+'x')]))

    @patch('westkite._secret',return_value='')
    @patch('westkite.requests.get')
    def test_off_without_access(self,get,secret):
        self.assertEqual(westkite.check(self.address)['status'],'disabled')
        get.assert_not_called()

    @patch('westkite._secret',return_value='test-only')
    @patch('westkite.requests.get')
    def test_redaction_and_cost_cap(self,get,secret):
        get.return_value=Mock(status_code=200)
        get.return_value.json.return_value={'data':{'results':[self.valid|dict(private='not for app')]},
                                           'billing':{'charged_usd':0,'balance_usd':100}}
        result=westkite.check(self.address)
        self.assertEqual(result,dict(status='street_match',source_url=self.valid['url'],charged_usd=0))
        self.assertEqual(get.call_args.kwargs['params']['max_cost_usd'],0)
        self.assertFalse(get.call_args.kwargs['allow_redirects'])
        get.side_effect=requests.ReadTimeout('some value')
        self.assertEqual(westkite.check(self.address),{'status':'unavailable'})
