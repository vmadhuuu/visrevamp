/**
 * Creates the ConVera post-session questionnaire (SUS + ConVera ratings) as a Google Form,
 * with responses collected in a new Google Sheet.
 *
 * How to use:
 *   1. Go to https://script.google.com and create a new project.
 *   2. Replace the contents of Code.gs with this file and save.
 *   3. Select the function createConVeraForm and click Run. Approve the permissions prompt.
 *   4. Open View > Logs (or the Execution log). It prints the participant link, the edit link
 *      and the responses spreadsheet link.
 *
 * Item wording matches ConVera_usability_study_data.xlsx (SUS and Ratings tabs) and
 * OBSERVATION_SHEET.md. Do not reword or reorder the SUS items: SUS scoring depends on the
 * standard order (odd items positive, even items negative).
 */
function createConVeraForm() {
  var form = FormApp.create('ConVera usability study: post-session questionnaire');
  form.setDescription(
    'Thank you for taking part. This questionnaire takes about 5 minutes. ' +
    'There are no right or wrong answers; we are evaluating the system, not you. ' +
    'Please do not enter your name or email. Your facilitator will give you a participant ID.'
  );
  form.setCollectEmail(false);
  form.setAllowResponseEdits(false);
  form.setLimitOneResponsePerUser(false);
  form.setProgressBar(true);
  form.setShowLinkToRespondAgain(false);
  form.setConfirmationMessage('Thank you! Your responses have been recorded.');

  // Participant ID (given by the facilitator, e.g. P01).
  form.addTextItem()
    .setTitle('Participant ID')
    .setHelpText('Your facilitator will tell you this (for example P01).')
    .setRequired(true)
    .setValidation(
      FormApp.createTextValidation()
        .requireTextMatchesPattern('^P[0-9]{2}$')
        .setHelpText('Use the format P01, P02, …')
        .build()
    );

  // Section 1: SUS (standard 10 items, 1–5).
  form.addPageBreakItem()
    .setTitle('Part 1 of 2: About the system overall')
    .setHelpText(
      'For each statement, choose how much you agree, from 1 (strongly disagree) to 5 (strongly agree). ' +
      'Answer quickly; your first reaction is best. If you are unsure, choose the middle (3).'
    );

  var sus = [
    'I think that I would like to use this system frequently.',
    'I found the system unnecessarily complex.',
    'I thought the system was easy to use.',
    'I think that I would need the support of a technical person to be able to use this system.',
    'I found the various functions in this system were well integrated.',
    'I thought there was too much inconsistency in this system.',
    'I would imagine that most people would learn to use this system very quickly.',
    'I found the system very cumbersome to use.',
    'I felt very confident using the system.',
    'I needed to learn a lot of things before I could get going with this system.'
  ];
  sus.forEach(function (text, i) {
    form.addScaleItem()
      .setTitle('Q' + (i + 1) + '. ' + text)
      .setBounds(1, 5)
      .setLabels('Strongly disagree', 'Strongly agree')
      .setRequired(true);
  });

  // Section 2: ConVera-specific ratings (1–7).
  form.addPageBreakItem()
    .setTitle('Part 2 of 2: About ConVera specifically')
    .setHelpText(
      'For each statement, choose how much you agree, from 1 (strongly disagree) to 7 (strongly agree).'
    );

  var ratings = [
    'I could tell whether a fix would change only this mention or the convention for all mentions.',
    'Before authorizing, I knew which other mentions a fix would change.',
    'The diagnosis helped me choose an appropriate fix.',
    'The Context layout helped me spot mentions used in similar ways.',
    'The Proposed entity layout and the flow diagram helped me see where mentions would end up.',
    'Seeing the source text (View 2) helped me judge whether a repair was right.',
    'I felt in control of what the system changed.',
    'I would trust the system to apply a refinement I had previewed and authorized.'
  ];
  ratings.forEach(function (text, i) {
    form.addScaleItem()
      .setTitle('R' + (i + 1) + '. ' + text)
      .setBounds(1, 7)
      .setLabels('Strongly disagree', 'Strongly agree')
      .setRequired(true);
  });

  form.addParagraphTextItem()
    .setTitle('Anything you want to add about these ratings? (optional)')
    .setRequired(false);

  // Collect responses in a new spreadsheet.
  var sheet = SpreadsheetApp.create('ConVera usability study: questionnaire responses');
  form.setDestination(FormApp.DestinationType.SPREADSHEET, sheet.getId());

  Logger.log('Participant link (send this): ' + form.getPublishedUrl());
  Logger.log('Edit link (keep private):     ' + form.getEditUrl());
  Logger.log('Responses spreadsheet:        ' + sheet.getUrl());
}
