import pandas as pd

from src.masking import mask_dob, mask_email, mask_name, mask_phone, mask_pii


def test_mask_name():
    assert mask_name(pd.Series(["John"])).tolist() == ["J***"]


def test_mask_email():
    assert mask_email(pd.Series(["john.doe@gmail.com"])).tolist() == ["j***@gmail.com"]


def test_mask_phone():
    assert mask_phone(pd.Series(["555-123-4567"])).tolist() == ["***-***-4567"]


def test_mask_dob():
    assert mask_dob(pd.Series(["1985-03-15"])).tolist() == ["1985-**-**"]


def test_missing_values_stay_missing():
    assert mask_name(pd.Series([None], dtype="str")).isna().all()


def test_mask_pii_does_not_change_input():
    df = pd.DataFrame({
        "first_name": ["John"], "last_name": ["Doe"], "email": ["j@x.com"],
        "phone": ["555-123-4567"], "address": ["1 Main Street"], "date_of_birth": ["1985-03-15"],
    })
    original = df.copy()
    mask_pii(df)
    pd.testing.assert_frame_equal(df, original)