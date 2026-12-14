from datetime import date
from decimal import Decimal

from django import forms

from .sleeves import PREFERENCES
from .scoring import CAPACITY_QUESTIONS, TOLERANCE_QUESTIONS


def choices(values):
    return [(value, value) for value in values]


class IntakeForm(forms.Form):
    birthYear = forms.RegexField(r"^[1-9][0-9]{3}$", error_messages={
        "required": "Enter a valid four-digit birth year.",
        "invalid": "Enter a valid four-digit birth year.",
    })
    initialInvestment = forms.DecimalField()
    monthlyContribution = forms.DecimalField(min_value=Decimal("0"))
    withdrawalExpectation = forms.ChoiceField(choices=choices(("yes", "no")))
    baseCurrency = forms.ChoiceField(choices=choices(("USD", "AED", "EUR", "GBP")))
    exclusions = forms.MultipleChoiceField(choices=choices(("none", "no_crypto", "sharia_only", "esg")))
    additionalCircumstances = forms.CharField(required=False, strip=False)

    def __init__(self, answers):
        super().__init__(data=answers)
        for field, options in PREFERENCES.items():
            self.fields[field] = forms.ChoiceField(required=False, choices=choices(options))
        for question in (*CAPACITY_QUESTIONS, *TOLERANCE_QUESTIONS):
            self.fields[question.key] = forms.ChoiceField(choices=choices(question.points))

    def clean(self):
        data = super().clean()
        for field in PREFERENCES:
            if not data.get(field):
                data.pop(field, None)  # Keep earlier saved submissions idempotent.
            elif not data.get("additionalCircumstances", "").strip():
                self.add_error("additionalCircumstances", "A note is required for a note preference.")
        return data

    def clean_birthYear(self):
        birth_year = int(self.cleaned_data["birthYear"])
        if birth_year > date.today().year:
            raise forms.ValidationError("Enter a year that has already started.")
        return birth_year

    def clean_initialInvestment(self):
        amount = self.cleaned_data["initialInvestment"]
        if amount <= 0:
            raise forms.ValidationError("Enter an amount greater than 0.")
        return str(amount)

    def clean_monthlyContribution(self):
        return str(self.cleaned_data["monthlyContribution"])

    def clean_exclusions(self):
        exclusions = set(self.cleaned_data["exclusions"])
        if "none" in exclusions and len(exclusions) > 1:
            raise forms.ValidationError("Choose None on its own, or select your preferences.")
        return sorted(exclusions)

    def clean_additionalCircumstances(self):
        if not isinstance(self.data.get("additionalCircumstances", ""), str):
            raise forms.ValidationError("Enter the additional circumstances as text.")
        return self.cleaned_data["additionalCircumstances"]
