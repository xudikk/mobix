// Python stopped (Ctrl+C, or the project's window was closed there): close this window too.
// A normal browser tab may not close itself, so it says what happened instead.
window.mobixStopped = function () {
  window.close();
  setTimeout(function () {
    var note = document.createElement('p');
    note.id = 'note';
    note.textContent = 'The preview stopped. Start it again with: python manage.py runserver';
    document.body.replaceChildren(note);
  }, 400);
};
window.addEventListener('flutter-first-frame', function () {
  var note = document.getElementById('note');
  if (note) note.remove();
});
