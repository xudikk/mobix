"""A contacts book: the classic list → create / edit / delete pattern.

The form is built from the model with forms.ModelForm, so adding a field to
Contact in models.py adds it to the form too.
"""

from mobix import Screen, forms, ui
from mobix.i18n import _

from .models import Contact


class ContactForm(forms.ModelForm):
    class Meta:
        model = Contact
        fields = ["name", "phone", "email", "company", "favorite", "notes"]

    def clean_email(self, value):
        if value and "@" not in value:
            raise forms.ValidationError(_("Enter a valid email address."))
        return value


def contact_list(request):
    q = request.query.get("q", "").strip()
    contacts = Contact.objects.all()
    if q:
        ids = set(Contact.objects.filter(name__icontains=q).values_list("pk", flat=True))
        ids |= set(Contact.objects.filter(phone__contains=q).values_list("pk", flat=True))
        contacts = contacts.filter(pk__in=list(ids))
    search = ui.TextField(
        hint_text=_("Search name or phone"), value=q, prefix_icon=ui.Icons.SEARCH,
        on_submit=lambda e: request.navigate("contacts", replace=True, q=e.control.value or ""),
    )
    rows = [
        ui.ListTile(
            leading=ui.CircleAvatar(content=ui.Text(c.name[:1].upper())),
            title=ui.Text(c.name),
            subtitle=ui.Text(" · ".join(x for x in (c.phone, c.company) if x)),
            trailing=ui.Icon(ui.Icons.STAR, color=ui.Colors.AMBER) if c.favorite else None,
            on_click=lambda e, pk=c.pk: request.navigate("contact-edit", pk=pk),
        )
        for c in contacts
    ]
    return Screen(
        title=_("Contacts"),
        actions=[ui.IconButton(icon=ui.Icons.ACCOUNT_CIRCLE, on_click=lambda e: request.navigate("account"))],
        fab=ui.FloatingActionButton(icon=ui.Icons.PERSON_ADD, on_click=lambda e: request.navigate("contact-new")),
        body=[search, ui.Muted(_("{n} contacts", n=len(rows))),
              *(rows or [ui.Empty(_("No contacts yet. Tap + to add one."))])],
    )


def _form_screen(request, contact=None):
    form = ContactForm(instance=contact)

    def save(e):
        if form.is_valid():
            form.save()
            request.toast(_("Saved"))
            request.back(refresh=True)

    def delete(e):
        def confirm(ev):
            request.page.pop_dialog()
            contact.delete()
            request.toast(_("Deleted"))
            request.back(refresh=True)

        request.page.show_dialog(ui.AlertDialog(
            title=ui.Text(_("Delete this contact?")), content=ui.Text(contact.name),
            actions=[ui.TextButton(_("Cancel"), on_click=lambda ev: request.page.pop_dialog()),
                     ui.FilledButton(_("Delete"), on_click=confirm)]))

    return Screen(
        title=_("Edit contact") if contact else _("New contact"),
        actions=[ui.IconButton(icon=ui.Icons.DELETE_OUTLINE, on_click=delete)] if contact else [],
        body=[*form.controls, ui.FilledButton(_("Save"), icon=ui.Icons.CHECK, on_click=save)],
    )


def contact_new(request):
    return _form_screen(request)


def contact_edit(request, pk):
    return _form_screen(request, Contact.objects.get(pk=pk))
