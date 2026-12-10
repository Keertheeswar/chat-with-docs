from docchat import pii


def test_masks_each_type_and_counts():
    text = ("Contact priya.sharma@example.com or +91 98765 43210. PAN ABCDE1234F, Aadhaar 2345 6789 0127 is not valid, "
            "card 4111 1111 1111 1111, server 10.0.0.12.")
    result = pii.mask(text)
    assert "[EMAIL]" in result.text and "[PHONE]" in result.text and "[PAN]" in result.text and "[CARD]" in result.text and "[IP]" in result.text
    assert result.counts["EMAIL"] == 1 and result.counts["CARD"] == 1
    assert "example.com" not in result.text and "4111" not in result.text


def test_checksums_prevent_false_positives():
    # 16 digits that fail Luhn stay as they are (an order number, not a card)
    assert "[CARD]" not in pii.mask("order 1234 5678 9012 3456").text
    assert pii.luhn_ok("4111111111111111") and not pii.luhn_ok("4111111111111112")
    # a random 12-digit number is not an Aadhaar unless the Verhoeff digit checks out
    assert "[AADHAAR]" not in pii.mask("ref 2345 6789 0127").text


def test_valid_aadhaar_is_masked():
    # 2345 6789 012x where x is the Verhoeff check digit
    for d in range(10):
        candidate = f"23456789012{d}"
        if pii.verhoeff_ok(candidate):
            assert pii.mask(f"Aadhaar {candidate}").counts == {"AADHAAR": 1}
            break
    else:
        raise AssertionError("no check digit matched")


def test_amounts_and_years_untouched():
    text = "Hotel limit INR 4,000 per night; policy from 2024; invoice 100045."
    assert pii.mask(text).text == text
