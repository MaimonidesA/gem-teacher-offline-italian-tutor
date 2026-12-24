/* Offline Story Time. Audio and drafts are stopped/scoped when leaving a profile. */
'use strict';
(() => {
  const DEFAULT_BOOK='little-prince',GUIDE='hitchhikers-guide',DIGITAL_GUIDE='hitchhikers-guide-digital',drafts=new Map(),lastChapter=new Map(),lastBook=new Map(),importDrafts=new Map();
  // An old shelf bookmark predates the digital edition. Only an explicit
  // switch to paper when both editions exist should keep opening paper.
  const PAPER_CHOICE=GUIDE+':paper';
  let root=null,m=null,profile=null,generation=0,chapterTicket=0,speechTicket=0,teacherTicket=0,narrationTicket=0,offlineTimer=0,printDialog=null,selectionTimer=0,selectionListener=null,selectionFrame=0,selectionGesture=null,selectionDismissTimer=0;
  let activeSpeechKey='',player=null,timings=[],frame=0,wordIndex=-1,recorder=null,handlers=null,saveQueue=Promise.resolve(),dockObserver=null;
  const copy={
    openPdf:['Ouvrir ce chapitre dans le PDF','Open this chapter in the PDF'],
    saveEpub:['Télécharger le livre complet','Download the complete book'],
    previousBooks:['Livres précédents','Previous books'],nextBooks:['Livres suivants','Next books'],volume:['Tome','Volume'],
    pageQuestions:['Questions de la page','Page questions'],chapterQuestions:['Questions du chapitre','Chapter questions'],
    nextQuestion:['Question suivante','Next question'],
    lastQuestion:['C’était la dernière question.','That was the last question.'],
    digital:['Lecture numérique','Digital read-along'],edition:['Édition','Edition'],
    continuous:['Lecture continue','Continuous reading'],pace:['Vitesse','Speed'],
    live:['Mode direct','Live mode'],
    liveHint:['Le micro s’ouvre après les questions et les réponses du professeur. Dites « continue », « page précédente », « questions » ou demandez une traduction.','The mic opens after questions and live replies. Say “continue”, “previous page”, “questions” or ask for a translation.'],
    liveIdle:['Micro fermé. Touchez Parler pour réessayer.','Mic off. Tap Speak to try again.'],
    firstPage:['Vous êtes au début du livre.','You’re at the start of the book.'],
    lastPage:['Fin du livre.','End of the book.'],
    nextChapterChoice:['Fin du chapitre. On passe au suivant ou on fait une pause pour les questions ?','End of the chapter. Shall we start the next chapter or pause for questions?'],
    continuousGuide:['Je lirai avec vous jusqu’à la fin du livre. Vous pouvez faire une pause quand vous voulez.','We’ll read through to the end of the book. You can pause at any time.'],
    keepReading:['Page suivante','Keep reading'],tryQuestions:['Questions','Questions'],
    turnChoice:['On continue la lecture ou on fait une pause pour les questions ?','Shall we keep reading or pause for the questions?'],
    chapterChoice:['Fin du chapitre. On reprend cette page ou on révise le chapitre ?','That’s the end of the chapter. Shall we review this page or the chapter?'],
    pageReview:['Cette page','This page'],chapterReview:['Le chapitre','The chapter'],
    tapResume:['Touchez Reprendre pour écouter la suite.','Tap Resume to keep listening.'],
    openText:['Voir le texte','Open text'],readListen:['Lire et écouter','Read and listen'],
    translation:['Traduction','Translation'],listenTranslation:['Écouter la traduction','Listen to translation'],
    translateTranscript:['Traduire la transcription','Translate transcript'],pageTranslate:['Traduire la page','Translate page'],
    listenBook:['Écouter le livre','Listen to book'],fromStart:['Depuis le début','From the start'],
    timed:['Suivi mot à mot','Word highlighting'],
    editionNote:['Ces leçons suivent les 35 chapitres du premier roman. Vérifiez le numéro dans votre édition italienne.','These lessons follow the first novel’s 35 numbered chapters. Check the numbering in your Italian edition.'],notebookNote:['Repères de lecture originaux, à utiliser avec votre propre exemplaire.','Original learning notes to read alongside your own copy.'],paper:['Livre papier','Paper book'],paperReady:['chapitres avec guide de lecture','chapters with a reading guide'],paperTitle:['Lisez dans votre livre papier','Read from your paper book'],paperIntro:['Ouvrez ce chapitre dans votre édition italienne. Faites une pause ici quand vous voulez lire à voix haute, poser une question ou garder une note.','Open this chapter in your Italian edition. Pause here whenever you want to read aloud, ask a question or keep a note.'],beforeReading:['Avant de lire','Before you read'],afterReading:['Après la lecture · repères du chapitre','After reading · chapter notes'],lessonNotes:['Repères et exercices préparés pour cette leçon.','Notes and exercises prepared for this lesson.'],languageFocus:['Un point de langue à observer','Language to notice'],paperReadHint:['Choisissez une ou deux phrases dans votre livre. Lisez-les, puis faites une pause pour écouter le retour du professeur et une question.','Choose a sentence or two from your book. Read them, then pause for your teacher’s feedback and a question.'],paperRecordNote:['Maximum 29 secondes. Le professeur s’appuie sur ce qu’il entend ; une transcription seule ne permet pas de confirmer la prononciation.','Up to 29 seconds. Your teacher uses what they hear; a transcript alone cannot confirm pronunciation.'],notes:['Mes notes de lecture','My reading notes'],notesHint:['Mots nouveaux, exemples, idées et questions à garder avec votre livre.','New words, examples, ideas and questions to keep with your book.'],saveNotes:['Enregistrer mes réponses et notes','Save my answers and notes'],savedNotes:['Réponses et notes enregistrées sur cet ordinateur.','Answers and notes saved on this computer.'],unsavedNotes:['Modifications à enregistrer.','Changes to save.'],savingNotes:['Enregistrement…','Saving…'],history:['Nos échanges sur ce chapitre','Our chapter conversation'],learner:['Vous','You'],notebookChapter:['Carnet de ce chapitre','Chapter notebook'],notebookBook:['Carnet du livre','Book notebook'],notebook:['Carnet de lecture','Reading notebook'],print:['Imprimer / enregistrer en PDF','Print / save as PDF'],printHint:['Imprimez ces pages pour les garder dans votre livre, ou choisissez « Enregistrer en PDF ».','Print these pages to keep in your book, or choose “Save as PDF”.'],lessonSources:['Références de préparation','Lesson references'],
    listenItalian:['Écouter en italien','Listen in Italian'],listenTranscript:['Écouter la transcription','Listen to transcript'],
    transcriptVoice:['Langue de la transcription','Transcript language'],speakQuestion:['Parler','Speak'],
    selectedSeekFailed:['Impossible de rejoindre ce mot dans l’enregistrement. La lecture reste en pause ; réessayez.', 'The recording could not seek to this word. Playback stays paused; please try again.'],
    selectedRead:['Lire d’ici','Read from here'],selectedUntimed:['Cet enregistrement n’a pas de repères fiables pour commencer ici. Écoutez-le avec le bouton Lecture.','This recording has no reliable word timing for starting here. Use Listen to play it.'],selectedNearby:['Départ au mot repéré le plus proche : « {word} ». Le mot sélectionné n’a pas de repère fiable.','Starting at the nearest timed word: “{word}”. The selected word has no reliable timing.'],
    selected:['Passage sélectionné','Selected passage'],selectedHint:['Sélectionnez un mot ou une phrase dans le texte pour demander de l’aide.','Select a word or phrase in the passage to ask for help.'],selectedClear:['Effacer la sélection','Clear selection'],selectedShorter:['Sélectionnez un passage plus court (1 500 caractères maximum).','Select a shorter passage (up to 1,500 characters).'],selectedQuestion:['Votre question sur le passage sélectionné','Your question about the selected passage'],
    title:['Lire ensemble','Story Time'],intro:['Une histoire en italien, une section à la fois.','An Italian story, one section at a time.'],
    library:['La bibliothèque','Your library'],chooseBook:['Choisir un livre','Choose a book'],textNeeded:['Texte à ajouter','Add text to begin'],chaptersReady:['chapitres prêts','chapters ready'],emptyHint:['Ajoutez votre édition italienne pour préparer les chapitres, écouter, traduire et discuter avec le professeur.','Add your Italian edition to prepare chapters, listen, translate and discuss with your teacher.'],importFor:['Importer pour','Import into'],single:['Un chapitre','One chapter'],chapterNumber:['Numéro du chapitre','Chapter number'],headings:['Le livre entier accepte des titres de chapitres en chiffres arabes ou romains, ou un fichier JSON avec une liste de chapitres.','A whole book can use Arabic or Roman chapter headings, or a JSON file containing a chapter list.'],
    chapters:['Les chapitres','Chapters'],chapter:['Chapitre','Chapter'],section:['Section','Section'],ready:['À lire','Ready to read'],done:['Terminé','Completed'],
    loading:['Ouverture du livre…','Opening your book…'],retry:['Réessayer','Try again'],import:['Ajouter une édition','Add an edition'],
    importTitle:['Importer un texte italien','Import Italian text'],whole:['Livre entier','Whole book'],text:['Texte italien','Italian text'],
    source:['Source du texte','Text source'],rights:['Licence ou autorisation','License or permission'],replace:['Remplacer ces chapitres et réinitialiser leur progression','Replace these chapters and reset their progress'],
    load:['Importer','Import'],missing:['Ajoutez le texte de ce chapitre pour commencer.','Add this chapter’s text to begin.'],support:['Langue d’aide','Help language'],
    listen:['Écouter','Listen'],pause:['Pause','Pause'],resume:['Reprendre','Resume'],repeat:['Réécouter','Listen again'],slow:['Lecture lente','Read slowly'],
    preparing:['Préparation de la voix et du suivi des mots…','Preparing narration and word timing…'],
    offlineReady:['Audio prêt hors connexion','Audio ready offline'],offlineLocal:['Lecture avec la voix locale','Reading with the local voice'],
    offlineAudio:['enregistrements conservés sur cet ordinateur','recordings stored on this computer'],offlineTiming:['sections avec suivi des mots','sections with word timing'],
    auto:['Automatique','Automatic'],recorded:['Enregistrement','Recording'],teacherVoice:['Voix du professeur','Teacher voice'],narration:['Narration','Narration'],
    cast:['Dialogues · IA','Dialogue · AI'],
    characters:['Voix des personnages','Character voices'],
    dubs:['YouTube · Doublage automatique italien','YouTube · Italian auto-dub'],
    dubHint:['Dans YouTube, choisissez ⚙ → Piste audio → Italiano si disponible. La traduction peut différer du livre. Pas de surlignage. Revenez ici pour reprendre la lecture locale.','In YouTube, choose ⚙ → Audio track → Italiano if available. The wording may differ from the book. There is no highlighting. Return here to resume local reading.'],
    restartPage:['La nouvelle voix reprend au début de cette page.','The new voice starts at the top of this page.'],
    narrator:['Narrateur','Narrator'],localNarrator:['Voix locale','Local voice'],
    automaticTranscript:['Transcription automatique de l’enregistrement : certains mots peuvent être inexacts.','Automatic transcript of the recording: some words may be inaccurate.'],
    askTeacher:['Une question au professeur','Ask your teacher'],
    askPlaceholder:['Que signifie ce mot ? Comment le prononcer ?','What does this word mean? How do I pronounce it?'],ask:['Demander','Ask'],askAloud:['Poser la question à voix haute','Ask aloud'],stopQuestion:['Terminer la question','Finish question'],
    aligned:['Suivi automatique des mots reconnus ; quelques mots peuvent ne pas être repérés.','Automatic timing follows recognized words; some words may not be matched.'],
    untimed:['Audio disponible sans minutage fiable des mots.','Audio available without reliable word timing.'],ended:['Une pause pour comprendre, lire et échanger.','Time to understand, read and discuss.'],
    translate:['Traduire','Translate'],explain:['Expliquer le passage','Explain the passage'],thinking:['Le professeur prépare sa réponse…','Your teacher is preparing a response…'],
    explanationEnglish:['Traduire en anglais','Translate to English'],explanationFrench:['Voir en français','Show French'],
    showEnglish:['Voir en anglais','Show English'],translatingExplanation:['Traduction…','Translating…'],
    yourTurn:['À vous de lire','Your turn to read'],readHint:['Lisez une ou deux phrases. Une pause ouvre le retour du professeur.','Read a sentence or two. Pause for your teacher’s feedback.'],
    record:['Lire à voix haute','Read aloud'],stopRecord:['Terminer et corriger','Finish and get feedback'],starting:['Ouverture du micro…','Opening the microphone…'],
    recordNote:['Maximum 29 secondes. Retour vocal si le modèle écoute l’audio ; sinon comparaison de transcription.','Up to 29 seconds. Audio feedback when supported; otherwise transcript comparison.'],
    heard:['Ce que le professeur a entendu','What your teacher heard'],teacher:['Le professeur','Your teacher'],feedbackListen:['Écouter le retour','Listen to feedback'],
    checkpoint:['Faisons une pause','Let’s take a moment'],answer:['Votre réponse en italien','Your answer in Italian'],check:['Recevoir un retour','Get feedback'],
    translateQuestion:['Traduire la question','Translate question'],listenQuestion:['Écouter la question','Listen to the question'],discuss:['Parlons de ce passage','Let’s discuss this passage'],discussionHint:['Une idée, une question, un détail qui vous touche…','An idea, a question, a detail that stays with you…'],send:['En parler','Discuss'],
    previous:['Précédent','Previous'],next:['Section suivante','Next section'],completeSection:['J’ai terminé cette section','Complete this section'],sectionDone:['Section terminée','Section completed'],
    finish:['À la fin du chapitre','At the end of the chapter'],finishHint:['Prenons du recul sur notre lecture.','Reflect on what we have read.'],completeChapter:['Terminer le chapitre','Complete chapter'],
    finishSections:['Terminez les sections avant de valider le chapitre.','Complete every section before finishing the chapter.'],chapterDone:['Chapitre terminé. Bravo pour cette lecture !','Chapter completed. Well done on your reading!'],
    progress:['sections terminées','sections completed'],saveError:['Progression non enregistrée.','Progress could not be saved.'],save:['Enregistrer à nouveau','Save again'],
    addAudio:['Ajouter un enregistrement de cette section','Add a recording for this section'],audioHint:['Le texte doit correspondre exactement. WAV ou MP3, 15 Mo et 3 minutes maximum.','Use a matching transcript. WAV or MP3, up to 15 MB and 3 minutes.'],
    timing:['Repères JSON facultatifs','Optional timing JSON'],timingHint:['Repères de mots : text, index, start et end (secondes).','Word markers: text, index, start and end (seconds).'],audioAdded:['Enregistrement prêt.','Recording ready.'],
    wrongBook:['Ce fichier correspond à un autre livre. Choisissez le livre indiqué dans le fichier avant de l’importer.','This file belongs to another book. Select the book named in the file before importing it.'],
    error:['Cette action a échoué. Réessayez.','That action failed. Please try again.'],noText:['Ajoutez du texte.','Add some text.'],noAnswer:['Écrivez votre réponse.','Write an answer.'],
    noAudio:['Choisissez un audio de 15 Mo maximum.','Choose an audio file of up to 15 MB.'],mic:['Autorisez le microphone dans votre navigateur.','Allow microphone access in your browser.'],noSpeech:['Aucune voix détectée. Réessayez une phrase courte.','No voice detected. Try one short sentence.'],
    speakAnswer:['Répondre à voix haute','Answer aloud'],speakDiscussion:['Discuter à voix haute','Talk aloud'],close:['Fermer','Close'],read:['Lecture','Reading']
  };
  const guidedCopy={
    title:['Votre leçon avec le professeur','Your teacher-guided lesson'],start:['Commencer la leçon guidée','Start guided lesson'],replay:['Réécouter le professeur','Listen to your teacher again'],stop:['Arrêter le guide','Stop guidance'],
    welcome:['Bonjour ! Je suis {teacher}. Nous allons découvrir le chapitre {chapter} ensemble.','Hello! I am {teacher}. Let’s explore chapter {chapter} together.'],
    paper:['Ouvrez ce chapitre dans votre livre italien. Lisez à votre rythme. Vous pouvez me lire une ou deux phrases avec le micro, puis faire une pause pour mon retour. Quand vous êtes prêt, nous répondrons aux questions une par une.','Open this chapter in your Italian book. Read at your own pace. You can read me a sentence or two with the microphone, then pause for feedback. When you are ready, we will answer one question at a time.'],
    reading:['Pour écouter le narrateur, utilisez le bouton en bas de l’écran. Vous pouvez aussi lire cette section vous-même. Vous pouvez arrêter la lecture pour me poser une question et reprendre au même endroit. Vous pouvez aussi me lire une ou deux phrases avec le micro pour recevoir un retour. Ensuite, je vous poserai une question en italien et j’attendrai votre réponse.','Use the button at the bottom of the screen to listen to the narrator, or read this section yourself. You can pause to ask me a question and resume at the same place. You can also read me a sentence or two with the microphone for feedback. Then I will ask one question in Italian and wait for your answer.'],
    ready:['J’ai lu · passons à la question','I have read · ask me a question'],wait:['Prenez votre temps. Répondez en italien, par écrit ou avec le micro. Je vous écoute quand vous lancez l’enregistrement.','Take your time. Answer in Italian, by typing or using the microphone. I listen when you start recording.'],
    write:['Écrire ma réponse','Write my answer'],answer:['Répondre au professeur','Answer your teacher'],next:['Continuer avec le professeur','Continue with your teacher'],feedback:['Voici mon retour. Vous pouvez le réécouter, corriger votre réponse ou me poser une question avant de continuer.','Here is my feedback. You can listen again, improve your answer or ask me something before continuing.'],
    review:['Il reste quelques pages à terminer. On les reprend ensemble ?','We still have a few pages to finish. Shall we go back to them together?'],
    sectionEnd:['Nous avons répondu aux questions de cette section. Si vous avez terminé votre lecture, continuons ensemble.','We have answered this section’s questions. If you have finished reading, let’s continue together.'],reflection:['Nous avons terminé les questions de lecture. Revenons sur le chapitre avec une dernière réflexion.','We have finished the reading questions. Let’s reflect on the chapter together.'],
    finish:['Nous avons terminé les questions du chapitre. Gardez vos idées et vos mots nouveaux dans votre carnet, puis validez la leçon quand vous êtes prêt.','We have finished this chapter’s questions. Keep your ideas and new words in your notebook, then finish the lesson when you are ready.'],done:['Bravo ! Votre chapitre est enregistré. Retrouvez vos réponses et poursuivez avec le prochain chapitre quand vous le souhaitez.','Well done! Your chapter is saved. Return to your answers or start the next chapter whenever you like.'],
    instruction:['Écouter les consignes','Listen to instructions'],before:['Écouter l’objectif de lecture','Listen to the reading goal'],context:['Écouter les repères','Listen to the chapter notes'],language:['Écouter le point de langue','Listen to the language focus'],support:['Écouter l’aide','Listen to the explanation']
  };
  const languageCopy={
    answer:['Votre réponse','Your answer'],
    practiceHint:['Pour expliquer le sens, vous pouvez répondre en français ou en anglais. Pour une phrase à inventer, essayez en italien.','You can explain meanings in French or English. For your own example sentences, try Italian.'],
    previousQuestions:['Mes réponses aux anciennes questions','My answers to earlier questions'],
    previousHint:['Ces réponses gardent leurs questions d’origine. Les nouveaux exercices de langue sont ci-dessus.','These answers keep their original questions. The new language exercises are above.'],
    reading:['Écoutons le narrateur ensemble. Vous pouvez faire une pause quand vous voulez. Je vous aiderai à comprendre les phrases. Après chaque page, vous pourrez choisir de poursuivre ou de faire un exercice.','Let’s listen together. Pause whenever you like and I’ll help you understand the sentences. After each page you can keep reading or try a question.'],
    wait:['À vous. Prenez votre temps.','Your turn. Take your time.'],
    nextReading:['On poursuit la lecture ?','Ready to keep reading?'],
    reflection:['Reprenons le chapitre avec une question de compréhension et un petit exercice d’italien.','Let’s review the chapter with a comprehension question and a short Italian exercise.'],
    finishHint:['Comprendre le chapitre et réutiliser son italien.','Understand the chapter and practise its Italian.']
  };
  const narratedBook=()=>m?.bookId===DIGITAL_GUIDE||!!m?.book?.series;
  const languageLesson=()=>(m?.bookId===DEFAULT_BOOK||narratedBook())&&m?.chapter?.mode!=='paper';
  const lt=k=>languageCopy[k]?.[state.data?.settings.base==='en'?1:0]||k;
  const gt=k=>(languageLesson()&&languageCopy[k]||guidedCopy[k])?.[m?.support==='en'?1:0]||k;
  const tr=k=>copy[k]?.[state.data?.settings.base==='en'?1:0]||k;
  const floatingCopy={
    controls:['Lecture et professeur','Reading and teacher'],talk:['Parler','Speak'],finish:['Envoyer','Send'],question:['Question','Question'],
    listening:['Je vous écoute…','Listening…'],paused:['En pause','Paused'],preparing:['Préparation de la voix…','Preparing speech…'],
    hint:['Posez votre question en italien ou en français. Vous pouvez aussi demander une explication plus simple.','Ask in Italian or French. You can also ask for a simpler explanation.'],
    simpler:['Plus simple · FR','Simpler French'],context:['À propos de ce que le professeur vient de dire','About what your teacher just said'],
    book:['Reprendre le livre','Resume the book'],cancel:['Annuler le micro','Cancel recording'],ready:['À votre rythme','At your own pace']
  };
  const ft=k=>floatingCopy[k]?.[state.data?.settings.base==='en'?1:0]||k;
  const navigationCopy={page:['Page','Page'],previousPage:['Page précédente','Previous page'],nextPage:['Page suivante','Next page'],previousChapter:['Chapitre précédent','Previous chapter'],nextChapter:['Chapitre suivant','Next chapter'],navigation:['Parcourir le livre','Browse the book'],missingChapter:['Le chapitre {chapter} n’est pas encore disponible. Ajoutez son texte pour continuer.','Chapter {chapter} is not available yet. Add its text to continue.']};
  const nt=k=>navigationCopy[k]?.[state.data?.settings.base==='en'?1:0]||k;
  const navigationAudioActions=['floating-toggle','floating-record','floating-ask','floating-book','floating-simplify','repeat','record','answer-record','discuss-record','guide-start','guide-replay','guide-question','guide-next','guide-answer','lesson-play','question-play','feedback-play','selection-read','selection-toolbar-read'];
  const navigationAudioSelector=navigationAudioActions.map(action=>`[data-story="${action}"]`).join(',');

  function pagePosition(){return m.chapter.mode==='paper'?`${tr('chapter')} ${m.chapter.number} / ${m.book.chapter_count}`:`${nt('page')} ${m.active+1} / ${m.chapter.sections.length} · ${tr('chapter')} ${m.chapter.number}`;}
  function pageDestination(delta){
    const c=m.chapter,index=m.active+delta;
    if(c.mode!=='paper'&&index>=0&&index<c.sections.length)return {chapter:c.number,index,label:nt(delta<0?'previousPage':'nextPage')};
    const number=c.number+delta,chapter=m.book.chapters.find(item=>item.number===number),label=nt(delta<0?'previousChapter':'nextChapter');
    if(number<1||number>m.book.chapter_count)return {disabled:true,label};
    if(!chapter?.ready)return {disabled:true,label,reason:nt('missingChapter').replace('{chapter}',number)};
    return {chapter:number,index:delta<0?'last':'first',label};
  }
  function pageButton(delta,action){
    const destination=pageDestination(delta),label=destination.label,arrow=delta<0?'‹':'›';
    return button(action,arrow,`${destination.disabled||m.navigating?'disabled':''} aria-label="${e(label)}" title="${e(destination.reason||label)}"`);
  }
  function pageNavigation(){
    const missing=[m.saveError?tr('saveError'):'',pageDestination(-1).reason,pageDestination(1).reason].filter(Boolean);
    return `<nav class="story-page-navigation is-floating" data-nav-location="floating" aria-label="${e(nt('navigation'))}" aria-busy="${!!m.navigating}">${pageButton(-1,'page-previous')}<span class="story-page-position" aria-live="polite">${e(pagePosition())}</span>${pageButton(1,'page-next')}${missing.length?`<small class="story-page-unavailable">${e([...new Set(missing)].join(' '))}</small>`:''}</nav>`;
  }
  function scrollToPage(behavior='smooth'){(root?.querySelector('.story-passage')||root?.querySelector('.story-reader-heading'))?.scrollIntoView({block:'start',behavior});}
  async function navigatePage(delta,listen=false){
    if(!section()||m.navigating||m.chapterLoading)return;
    const destination=pageDestination(delta);if(destination.disabled)return;
    const token=generation,c=m.chapter,ticket=chapterTicket,guided=listen&&!!m.guide;
    // Keep the element unlocked by the initial Listen tap, even across chapters.
    const reuse=listen?player:null;
    if(listen)pauseNarration();
    else stopAudio();
    stopTeacher();cancelRecording();clearSelection();m.navigating=true;draw();
    const turn=speechTicket;
    try{
      if(!await saveProgress()||!live(token)||m.chapter!==c||ticket!==chapterTicket||turn!==speechTicket)return;
      if(destination.chapter===c.number){
        m.navigating=false;
        move(destination.index-m.active,false,false);
      }
      else{
        const loading=loadChapter(destination.chapter,destination.index),opening=speechTicket;
        await loading;
        if(!live(token)||ticket+1!==chapterTicket||m.chapter?.number!==destination.chapter||opening!==speechTicket)return;
        void saveProgress();
      }
      if(guided)m.guide={stage:'reading',scope:'section',qid:null};
      scrollToPage(listen?'instant':'smooth');
      if(listen)return play(false,null,reuse);
    }finally{if(live(token)&&m.chapter===c&&m.navigating){m.navigating=false;draw();}}
  }

  const e=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  // Escape every character before adding the two supported emphasis tags.
  const emphasis=text=>e(text).replace(/\*\*([^*\n]+)\*\*/g,'<strong>$1</strong>').replace(/(^|[^*])\*([^*\n]+)\*(?!\*)/g,'$1<em>$2</em>');
  function resultSpeechSegments(result){
    const parts=result?.speech_segments;
    return Array.isArray(parts)&&parts.length&&parts.every(part=>typeof part?.text==='string'&&part.text.trim()&&['it','fr','en'].includes(part.language))?parts:null;
  }
  function resultSpeechParts(result){return resultSpeechSegments(result)||[{text:result?.text||'',language:result?.language||m.support}];}
  function savedFeedback(answer){return answer?.feedback?{text:answer.feedback,language:answer.language,...(answer.speech_segments?{speech_segments:answer.speech_segments}:{})}:null;}
  function speechChunks(value,limit=1500){
    let text=String(value||'').trim();const chunks=[];
    while(text.length>limit){
      const head=text.slice(0,limit),sentence=[...head.matchAll(/[.!?…][”"'»)\]]*\s+|\n+/g)].at(-1),space=[...head.matchAll(/\s+/g)].at(-1);
      let cut=sentence&&sentence.index+sentence[0].length>=limit/2?sentence.index+sentence[0].length:space?.index||limit;
      if(cut===limit&&/[\uD800-\uDBFF]/.test(text[cut-1]))cut--;
      chunks.push(text.slice(0,cut).trim());text=text.slice(cut).trimStart();
    }
    if(text)chunks.push(text);return chunks;
  }
  const live=t=>t===generation&&root&&m&&profile===state.profileId&&state.view==='story';
  const section=()=>m?.chapter?.sections?.[m.active];
  const bookKey=()=>`${profile}:${m.bookId}`;
  const key=(n=m?.chapter?.number)=>`${bookKey()}:${n}`;
  const stored=(name,fallback)=>{try{return localStorage.getItem('parliamo.story.'+name)||fallback;}catch{return fallback;}};
  function remember(name,value){try{localStorage.setItem('parliamo.story.'+name,String(value));}catch{/* Memory retains the selection when storage is disabled. */}}
  const request=(url,data,p=profile)=>api(url,data,p);
  const button=(action,label,attrs='')=>`<button type="button" data-story="${action}" ${attrs}>${e(label)}</button>`;
  const busy=k=>m.busy.has(k);
  function url(value){try{const u=new URL(value);return ['http:','https:'].includes(u.protocol)?u.href:'';}catch{return '';}}
  function originalLinks(c){
    if(!c.original_number)return '';
    const label='PDF '+e(tr('chapter'))+' '+e(c.original_number);
    const pdf=c.pdf_page?`<a href="/story/hpmor.pdf#page=${e(c.pdf_page)}" target="_blank" rel="noopener" title="${e(tr('openPdf'))}">${label} ↗</a>`:label;
    const epub=c.has_epub?` · <a href="/story/hpmor.epub" download="HPMOR-Italiano.epub" title="${e(tr('saveEpub'))}">EPUB ↓</a>`:'';
    return ' · '+pdf+epub;
  }
  function dubbedEpisodes(c){
    const links=(c.italian_dubs||[]).filter(v=>/^[\w-]{11}$/.test(v.id)).map(v=>
      `<a data-story="dub" href="https://www.youtube.com/watch?v=${e(v.id)}" target="_blank" rel="noopener noreferrer">${e(tr('chapter'))} ${e(v.label)} ↗</a>`);
    if(!links.length)return '';
    return `<details class="story-dubs"><summary>${e(tr('dubs'))}</summary><p>${e(tr('dubHint'))}</p>${links.join(' ')}</details>`;
  }
  function source(s={}){
    const link=url(s.url),license=url(s.license_url);
    return `<div class="story-source">${e(tr('source'))}: ${link?`<a href="${e(link)}" target="_blank" rel="noopener noreferrer">${e(s.title)}</a>`:e(s.title||'')}${s.translator?` · ${e(s.translator)}`:''} ${license?` · <a href="${e(license)}" target="_blank" rel="noopener noreferrer">${e(s.rights)}</a>`:e(s.rights||'')}</div>`;
  }
  function translationButtons(action,key,label,extra=''){
    const selected=action==='selection-toolbar-translate'&&m.selection.view!=='translate'?null:m.results[key]?.language,disabled=busy(key)||m.recording||m.navigating;
    const languages=m.support==='en'?['en','fr']:['fr','en'];
    return `<span class="story-translate" role="group" aria-label="${e(label)}"><span>${e(label)}</span>${languages.map(lang=>{
      const name=lang==='fr'?'Français':'English';
      return button(action,lang.toUpperCase(),`data-language="${lang}" title="${name}" aria-label="${e(label)} · ${name}" aria-pressed="${selected===lang}" ${disabled?'disabled':''} ${extra}`);
    }).join('')}</span>`;
  }
  function transcriptPlayback(result,key){
    const lang=result.heard_language||'it';
    return `<span class="story-transcript-player">
      <button type="button" data-story="transcript-play" data-parent="${e(key)}" aria-label="${e(tr('listenTranscript'))}" ${m.recording?'disabled':''}>${icon('volume')} ${e(tr('listen'))}</button>
      <select data-field="transcript-language" data-parent="${e(key)}" aria-label="${e(tr('transcriptVoice'))}">${['it','fr','en'].map(code=>`<option value="${code}" ${lang===code?'selected':''}>${code.toUpperCase()}</option>`).join('')}</select>
    </span>`;
  }
  const displayedReply=result=>result?.showEnglish?result.english:result;
  function replyContent(result,resultKey){
    const shown=displayedReply(result),language=shown.language||m.support;
    const translated=shown!==result||result.translation;
    const title=translated?tr('translation'):tr('teacher')+' · '+teacherInfo().name;
    const play=button('feedback-play',tr(translated?'listenTranslation':'feedbackListen'),`class="story-text-button" data-result="${e(resultKey)}" ${m.recording||result.translating?'disabled':''}`);
    const body=`<small>${e(title)} · ${e(language.toUpperCase())}</small><p lang="${language==='en'?'en':'fr'}">${emphasis(shown.text)}</p>`;
    if(!result.explanation)return body+play;
    const label=result.translating?'translatingExplanation':result.showEnglish?'explanationFrench':result.english?'showEnglish':'explanationEnglish';
    const toggle=button('explanation-translate',tr(label),`data-result="${e(resultKey)}" ${m.recording||m.navigating||result.translating?'disabled':''}`);
    const error=result.translationError?`<div class="story-explanation-error" role="alert">${e(result.translationError)}</div>`:'';
    return `<div data-story-explanation="${e(resultKey)}" aria-live="polite">${body}<div class="story-explanation-actions">${play}${toggle}</div>${error}</div>`;
  }
  function feedback(result,resultKey){
    if(!result)return '';
    const transcriptKey='transcript:'+resultKey;
    const transcript=result.heard?`<div class="story-heard"><small>${e(tr('heard'))}</small><p dir="auto">${e(result.heard)}</p>
      ${transcriptPlayback(result,resultKey)}
      ${translationButtons('transcript-translate',transcriptKey,tr('translateTranscript'),`data-parent="${e(resultKey)}"`)}
      ${busy(transcriptKey)?`<p role="status">${e(tr('thinking'))}</p>`:feedback(m.results[transcriptKey],transcriptKey)}</div>`:'';
    return `<div class="story-feedback" data-verbatim>${transcript}${replyContent(result,resultKey)}</div>`;
  }
  async function toggleExplanation(key){
    const result=m.results[key],token=generation;
    if(!result?.explanation||result.translating||recorder||m.navigating)return;
    pauseNarration();stopTeacher();
    // Replace only this answer, leaving the quote, transcript and draft intact.
    const refresh=()=>{
      if(!live(token)||m.results[key]!==result)return;
      const el=root.querySelector(`[data-story-explanation="${CSS.escape(key)}"]`);
      if(!el)return;
      const focused=el.contains(document.activeElement);
      el.outerHTML=replyContent(result,key);
      if(focused)root.querySelector(`[data-story="explanation-translate"][data-result="${CSS.escape(key)}"]`)?.focus({preventScroll:true});
      updateSpeechButtons();positionFloating();positionSelectionToolbar();
    };
    if(result.english){result.showEnglish=!result.showEnglish;refresh();return;}
    result.translating=true;result.translationError='';refresh();
    try{
      result.english=await request('/api/story/explanation-translation',{
        text:result.text,speech_segments:resultSpeechSegments(result)||undefined,language:'en'
      });
      result.showEnglish=true;
    }catch(error){result.translationError=errorText(error);}
    finally{result.translating=false;refresh();}
  }
  function narratorName(){
    if(m.narration==='imported')return m.chapter.source?.narrator||tr('recorded');
    if(m.voice==='teacher')return teacherInfo().name;
    if(narratorNames[m.narration])return narratorNames[m.narration];
    if(narratorNames[m.voice])return narratorNames[m.voice];
    if(!m.narration&&(hasRecording()||m.offline?.voices?.length))return autoVoice();
    return m.narration?teacherInfo(m.narration).name:m.chapter.source?.narrator||tr('localNarrator');
  }
  function teacherContext(){
    const part=audioPlayer.segment||m?.lastTeacherContext;
    return part?.text&&['it','fr','en'].includes(part.language)?{text:part.text.slice(0,12000),language:part.language}:null;
  }
  function floatingState(){
    if(m.recording)return 'recording';
    if(m.liveRequest)return 'thinking';
    if(audioPlayer.active)return audioPlayer.paused||audioPlayer.phase==='blocked'?'teacher-paused':audioPlayer.phase==='playing'?'teacher-playing':'loading';
    if(m.speechLoading)return 'loading';
    return player?(player.paused?'narrator-paused':'narrator-playing'):'idle';
  }
  const hasNextPage=()=>m.active+1<m.chapter.sections.length;
  const breakPrompt=()=>copy[hasNextPage()?'turnChoice':pageDestination(1).disabled?'chapterChoice':'nextChapterChoice'][m.support==='en'?1:0];
  function pageBreak(){
    if(!m.atEnd||m.dockOpen||m.recording&&recorder?.action!=='live'||m.navigating||m.exercise)return '';
    const next=hasNextPage(),destination=pageDestination(1);
    return `<section class="story-page-break" aria-live="polite">
      ${m.continuous?(destination.disabled&&!destination.reason?`<p>${e(tr('lastPage'))}</p>`:''):`<p lang="${e(m.support)}">${e(breakPrompt())}</p>`}
      <div>
        ${!destination.disabled?button('end-continue',next?tr('keepReading'):nt('nextChapter'),'class="story-primary"'):''}
        ${section().questions.length?button('end-questions',tr(next?'tryQuestions':'pageReview')):''}
        ${!next&&m.chapter.questions.length?button('end-chapter',tr('chapterReview')):''}
      </div>
    </section>`;
  }
  function liveReply(){
    const reply=m.liveReply;
    if(!m.liveMode||!reply||m.dockOpen)return '';
    const explanation=m.results[reply.explanationKey];
    return `<div class="story-live-reply" role="status">
      ${reply.heard?`<small>${e(tr('learner'))} · ${e(reply.heard)}</small>`:''}
      ${explanation?.explanation?replyContent(explanation,reply.explanationKey):reply.text?`<p lang="${e(reply.language||state.data.settings.base)}">${emphasis(reply.text)}</p>`:''}
    </div>`;
  }
  function floatingControls(){
    if(!section()||m.chapterLoading||m.loading)return '';
    const k='ask:'+section().id,draft='floating-'+k,context=teacherContext(),waiting=busy(k),recording=!!recorder;
    const liveTurn=recorder?.action==='live'||m.liveRequest;
    return `<aside class="story-floating-controls" aria-label="${e(ft('controls'))}" data-playback="${floatingState()}">
      <div class="story-floating-heading"><div class="story-floating-status" role="status" aria-live="polite"></div>${m.chapter.mode!=='paper'?button('floating-book',player?ft('book'):tr('listenBook'),'class="story-text-button" hidden'):''}</div>${pageNavigation()}
      ${pageBreak()}
      ${liveReply()}
      <div class="story-floating-actions">${button('floating-toggle',tr('listen'),'class="story-primary"')}${button('floating-record',ft(recording?'finish':'talk'),`class="${recording?'story-recording':''}" ${m.recording==='starting'||waiting?'disabled':''}`)}${liveTurn?button('floating-cancel',ft('cancel')):button('floating-ask',tr(m.dockOpen?'close':'ask'),`aria-expanded="${!!m.dockOpen}" aria-controls="story-floating-question-panel"`)}</div>
      ${m.dockOpen?`<div id="story-floating-question-panel" class="story-floating-question-panel"><p>${e(ft('hint'))}</p>${context?`<details class="story-floating-context"><summary>${e(ft('context'))}</summary><blockquote lang="${e(context.language)}">${e(context.text)}</blockquote></details>`:''}
      <form data-story-form="floating-ask"><label class="story-visually-hidden" for="story-floating-question">${e(tr('askTeacher'))}</label><textarea id="story-floating-question" rows="2" maxlength="2500" data-draft="${e(draft)}" placeholder="${e(tr('askPlaceholder'))}" required>${e(m.drafts[draft]||'')}</textarea><button ${waiting||recording?'disabled':''}>${e(tr(waiting?'thinking':'ask'))}</button></form>
      <div class="story-floating-shortcuts">${context?button('floating-simplify',ft('simpler'),waiting||recording?'disabled':''):''}${recording?button('floating-cancel',ft('cancel')):''}</div>
      ${m.error?`<p class="story-floating-error" role="alert">${e(m.error)}</p>`:''}${feedback(m.results[k],k)}</div>`:''}</aside>`;
  }
  function updateFloating(){
    const dock=root?.querySelector('.story-floating-controls');if(!dock||!m)return;
    const decision=dock.querySelector('.story-page-break');
    if(decision)decision.hidden=!!m.selection;
    const playback=floatingState(),recording=!!recorder,teacher=audioPlayer.active,context=teacherContext();dock.dataset.playback=playback;
    const role=teacher?`${teacherInfo().name} · ${(context?.language||m.support).toUpperCase()}`:recording||m.liveRequest?teacherInfo().name:m.chapter.mode!=='paper'?tr('narrator')+' · '+narratorName():teacherInfo().name;
    const status=recording?tr(m.recording==='starting'?'starting':'askAloud'):playback==='loading'?ft('preparing'):playback.endsWith('-paused')?ft('paused'):playback.endsWith('-playing')?'':m.busy.size?tr('thinking'):ft('ready');
    const label=m.liveRequest?tr('thinking'):recording&&m.recording!=='starting'?ft('listening'):status;
    const quote=dock.querySelector('.story-floating-context blockquote');if(quote&&context){if(quote.textContent!==context.text)quote.textContent=context.text;quote.lang=context.language;}
    const output=dock.querySelector('.story-floating-status'),value=`${m.liveMode?tr('live')+' · ':''}${role}${label?' · '+label:''}`;if(output.textContent!==value)output.textContent=value;
    const book=dock.querySelector('[data-story="floating-book"]');
    if(book){book.hidden=!teacher||recording||m.atEnd;book.disabled=m.navigating;}
    const toggle=dock.querySelector('[data-story="floating-toggle"]'),canPause=teacher&&!audioPlayer.paused&&audioPlayer.phase!=='blocked'||m.speechLoading||player&&!player.paused;
    const paperIdle=m.chapter.mode==='paper'&&!teacher,openText=paperIdle&&hasDigitalGuide();
    const canResume=teacher||player&&!player.ended||Number.isInteger(m.resumeWord);
    toggle.textContent=tr(openText?'openText':canPause?'pause':canResume?'resume':m.atEnd?'fromStart':'listen');
    toggle.setAttribute('aria-label',`${toggle.textContent} · ${openText?tr('digital'):role}`);
    toggle.disabled=m.navigating||recording||!!m.liveRequest||(paperIdle&&!openText);
    const mic=dock.querySelector('[data-story="floating-record"]');mic.textContent=ft(recording?'finish':'talk');mic.disabled=m.navigating||!!m.liveRequest||m.recording==='starting'||busy('ask:'+section().id);mic.classList.toggle('story-recording',recording);
    mic.setAttribute('aria-label',tr(recording?'stopQuestion':'askAloud'));
    if(m.navigating)root.querySelectorAll(navigationAudioSelector).forEach(button=>button.disabled=true);
    positionFloating();
  }
  function teacherAudioChanged(event){
    if(!live(generation))return;
    const {segment,phase,reason}=event.detail;
    if(segment)m.lastTeacherContext={text:segment.text,language:segment.language};
    if(phase==='idle'){
      activeSpeechKey='';
      const prompt=m.livePrompt;m.livePrompt=null;
      if(reason==='completed'&&prompt&&m.liveMode&&!document.hidden&&!m.selection&&!m.dockOpen
          &&!m.navigating&&!recorder&&!m.busy.size&&!document.activeElement?.matches('textarea,input[type="text"]'))
        void record('live',prompt.qid);
    }
    updateSpeechButtons();
    updateFloating();
  }
  function positionFloating(){
    const dock=root?.querySelector('.story-floating-controls'),story=root?.querySelector('.story-root');if(!dock||!story)return;
    const viewport=window.visualViewport,inset=Math.max(0,innerHeight-(viewport?.height||innerHeight)-(viewport?.offsetTop||0));
    dock.style.setProperty('--story-viewport-inset',inset+'px');dock.classList.toggle('is-keyboard',inset>100);
    dock.style.setProperty('--story-visible-height',(viewport?.height||innerHeight)+'px');
    story.style.paddingBottom=(dock.getBoundingClientRect().height+32)+'px';
  }
  function toggleFloating(){
    if(recorder)return;
    if(audioPlayer.active){if(audioPlayer.paused||audioPlayer.phase==='blocked')audioPlayer.resumePlayback();else audioPlayer.pausePlayback();updateFloating();return;}
    if(m.speechLoading){pauseNarration();updateFloating();return;}
    if(m.chapter.mode==='paper'&&hasDigitalGuide())return selectBook(DIGITAL_GUIDE);
    return play();
  }
  function openFloatingQuestion(focus=false){
    pauseNarration();audioPlayer.pausePlayback();m.dockOpen=!m.dockOpen;draw();
    if(focus&&m.dockOpen)root.querySelector('#story-floating-question')?.focus({preventScroll:true});
  }
  function question(q,scope){
    const k=`answer:${q.id}`,saved=m.answers[q.id],answer=typeof saved==='string'?saved:saved?.answer||'';
    const result=m.results[k]||savedFeedback(saved);
    return `<article class="story-question ${m.guide?.qid===q.id?'is-guided':''}" data-question-card="${e(q.id)}"><p class="story-question-prompt" lang="it">${e(q.prompt)}</p>${button('question-play',tr('listenQuestion'),`class="story-text-button" data-question="${e(q.id)}" data-scope="${scope}"`)}${translationButtons('question-translation','question:'+q.id,tr('translateQuestion'),`data-question="${e(q.id)}" data-scope="${scope}"`)}${feedback(m.results['question:'+q.id],'question:'+q.id)}<form data-story-form="answer" data-question="${e(q.id)}" data-scope="${scope}"><label>${e(languageLesson()?lt('answer'):tr('answer'))}<textarea rows="2" lang="it" maxlength="2500" data-draft="${e(k)}" required>${e(m.drafts[k]??answer)}</textarea></label><button ${busy(k)?'disabled':''}>${e(tr(busy(k)?'thinking':'check'))}</button></form>${button('answer-record',tr(recorder?.qid===q.id?'stopRecord':'speakAnswer'),`data-question="${e(q.id)}" ${busy(k)?'disabled':''}`)}${inlineGuide()&&m.guide.stage==='feedback'?'':feedback(result,k)}</article>`;
  }
  function importer(){
    const d=m.importDraft;
    return `<section class="story-card story-import"><div class="story-card-heading"><div><p class="story-eyebrow">${e(tr('importFor'))} · ${e(m.book?.title||'')}</p><h2>${e(tr('importTitle'))}</h2></div>${button('import-toggle',tr('close'))}</div><form data-story-form="import"><label>${e(tr('chapter'))}<select data-field="import-target"><option value="book" ${d.target==='book'?'selected':''}>${e(tr('whole'))}</option><option value="chapter" ${d.target==='chapter'?'selected':''}>${e(tr('single'))}</option></select></label>${d.target==='chapter'?`<label>${e(tr('chapterNumber'))}<input type="number" min="1" max="${m.book?.chapter_limit||1000}" required data-field="import-number" value="${e(d.number)}"></label>`:`<p class="story-import-hint">${e(tr('headings'))}</p>`}<label>TXT / JSON<input type="file" accept=".txt,.json" data-field="text-file"></label><label>${e(tr('text'))}<textarea rows="6" data-field="import-text" maxlength="1000000">${e(d.text)}</textarea></label><div class="story-form-grid"><label>${e(tr('source'))}<input data-field="source-title" value="${e(d.title)}"></label><label>URL<input type="url" data-field="source-url" value="${e(d.url)}"></label></div><label>${e(tr('rights'))}<input data-field="source-rights" value="${e(d.rights)}"></label><label class="story-check"><input type="checkbox" data-field="replace" ${d.replace?'checked':''}>${e(tr('replace'))}</label><button class="story-primary" ${busy('import')?'disabled':''}>${e(tr('load'))}</button></form></section>`;
  }
  function offlinePanel(){const o=m.offline;if(m.chapter?.mode==='paper'||m.book?.paper_chapters===m.book?.chapter_count&&m.book?.chapter_count)return '';return o?`<div class="story-offline" role="status"><strong>${e(tr(!o.sections?'textNeeded':o.ready?'offlineReady':'offlineLocal'))}</strong><span>${o.audio_ready} / ${o.sections} ${e(tr('offlineAudio'))}</span><span>${o.timings_ready} / ${o.sections} ${e(tr('offlineTiming'))}</span></div>`:'';}
  const offlineFinished=()=>m.book?.paper_chapters===m.book?.chapter_count&&m.book?.chapter_count||m.offline&&(!m.offline.sections||(m.offline.ready&&m.offline.timings_checked>=m.offline.sections));
  const narratorNames={nicola:'Nicola',giorgio:'Giorgio',get cast(){return narratedBook()?tr('cast'):null;}};
  const hasRecording=()=>m.chapter?.recordings?.includes(section()?.id);
  const autoVoice=()=>m.chapter?.source?.narrator||(hasRecording()?tr('recorded'):narratorNames[m.offline?.narrator]||tr('auto'));
  const voiceRoles=()=>`${tr('narrator')}: ${narratorName()} · ${tr('teacher')}: ${teacherInfo().name}`;
  async function refreshOffline(token){
    if(!live(token))return;
    if(!document.hidden)try{
      const result=await request(`/api/story/offline?book_id=${encodeURIComponent(m.bookId)}`);
      if(!live(token))return;
      m.offline=result;
      const panel=root.querySelector('.story-offline');
      if(panel)panel.outerHTML=offlinePanel();
      else root.querySelector('.story-book-cover')?.insertAdjacentHTML('afterend',offlinePanel());
      const choice=root.querySelector('.story-narration');
      if(choice){
        if(narratorNames[m.voice]&&!result.voices?.includes(m.voice))m.voice='auto';
        choice.innerHTML=narratorControl();
        root.querySelector('.story-voice-roles').textContent=voiceRoles();
        updateFloating();
      }
    }catch{/* Reading remains available if a status refresh fails. */}
    if(live(token)&&!offlineFinished())offlineTimer=setTimeout(()=>void refreshOffline(token),30000);
  }
  const hasDigitalGuide=()=>m.books.some(book=>book.id===DIGITAL_GUIDE&&book.ready_chapters>book.paper_chapters);
  // Original gilt stamps stay sharp on phones and require no image downloads.
  const volumeMarks=[
    '<path d="M32 1 47 19 32 37 17 19ZM10 19h44M32 1v36M17 19l15-8 15 8-15 8Z"/><circle cx="32" cy="19" r="13"/><circle cx="8" cy="19" r="2"/><circle cx="56" cy="19" r="2"/>',
    '<path d="M33 19a2 2 0 0 0-4 0 5 5 0 0 0 10 0 8 8 0 0 0-16 0 11 11 0 0 0 22 0 14 14 0 0 0-28 0 17 17 0 0 0 34 0"/><circle cx="9" cy="22" r="2"/><circle cx="54" cy="11" r="2"/>',
    '<path d="M35 3a16 16 0 1 0 11 25A17 17 0 0 1 35 3ZM41 7l2 5 5 2-5 2-2 5-2-5-5-2 5-2Z"/><circle cx="11" cy="8" r="1"/><circle cx="53" cy="24" r="1"/>',
    '<path d="M21 25a11 11 0 0 1 22 0ZM6 25h52m-44 5h36m-26 5h16M32 2v8M17 6l5 7m-13 1 8 5m30-13-5 7m13 1-8 5"/>',
    '<path d="M32 1l4 6-2 17h-4L28 7ZM23 24h18M32 24v8M13 11l8 7m30-7-8 7"/><circle cx="32" cy="34" r="2"/><circle cx="10" cy="9" r="2"/><circle cx="54" cy="9" r="2"/>',
    '<path d="M12 14l9-10h22l9 10-20 21ZM12 14h40M21 4l11 31L43 4M24 14l8-10 8 10M5 22l6 4m48-4-6 4"/>'
  ];
  function coverMark(book){
    const motif=volumeMarks[book.volume-1]||(book.id===DEFAULT_BOOK
      ? '<path d="M32 2l3 13 12 4-12 3-3 14-3-14-12-3 12-4Z"/><path d="m9 6 1 4 4 1-4 1-1 4-1-4-4-1 4-1Zm45 15 1 4 4 1-4 1-1 4-1-4-4-1 4-1Z" fill="currentColor"/>'
      : '<circle cx="32" cy="19" r="14"/><ellipse cx="32" cy="19" rx="29" ry="5" transform="rotate(-20 32 19)"/><path d="M19 14q10 3 21-7M25 31q9-7 20-7"/><circle cx="9" cy="8" r="2"/>');
    return `<svg class="story-book-symbol" aria-hidden="true" viewBox="0 0 64 38" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round" fill="none">${motif}</svg>`;
  }
  function bookReadiness(book){
    const ready=book.ready_chapters-book.paper_chapters;
    return [book.paper_chapters?`${book.paper_chapters} ${tr('paperReady')}`:'',
      ready?`${ready} / ${book.chapter_count} ${tr('chaptersReady')}`:''].filter(Boolean).join(' · ')||tr('textNeeded');
  }
  function bookChooser(){
    const digital=hasDigitalGuide();
    const books=m.books.filter(book=>book.id!==(digital?GUIDE:DIGITAL_GUIDE));
    if(!books.length)return '';
    const turn=(step,label)=>button('shelf-scroll',step<0?'‹':'›',
      `class="story-shelf-arrow" aria-controls="story-shelf" aria-label="${e(tr(label))}" data-step="${step}" hidden`);
    return `<section class="story-books" aria-label="${e(tr('chooseBook'))}">
      <div class="story-shelf-heading">
        <h2>${e(tr('library'))} <span>· ${books.length}</span></h2>
        ${turn(-1,'previousBooks')}${turn(1,'nextBooks')}
      </div>
      <div class="story-shelf" id="story-shelf">${books.map(b=>{
        const selected=b.id===m.bookId||(m.bookId===GUIDE&&b.id===DIGITAL_GUIDE);
        const status=(b.id===DIGITAL_GUIDE?tr('readListen')+' · ':'')+bookReadiness(b);
        const volume=b.volume?`${tr('volume')} ${b.volume}`:'';
        const label=[b.series,volume,b.title,b.author,status].filter(Boolean).join(' · ');
        return `<button type="button" class="story-book-choice ${selected?'is-selected':''}"
          data-story="book" data-book="${e(b.id)}" data-volume="${e(b.volume)}"
          aria-pressed="${selected}" aria-label="${e(label)}" title="${e(label)}">
          ${b.series?`<span class="story-collection" lang="it">${e(b.id.startsWith('hpmor-')?'Harry Potter':b.series)}</span>`:''}
          ${coverMark(b)}
          <strong lang="it">${e(b.title)}</strong>
          <small>${e(volume||b.author)}</small>
          <span class="story-book-readiness story-visually-hidden">${e(status)}</span>
        </button>`;
      }).join('')}</div>
    </section>`;
  }
  function updateShelf(event){
    const shelf=root?.querySelector('.story-shelf');
    if(!shelf)return;
    if(event?.type==='resize')revealVolume(shelf);
    const max=shelf.scrollWidth-shelf.clientWidth;
    for(const arrow of root.querySelectorAll('.story-shelf-arrow')){
      arrow.hidden=max<=1;
      arrow.disabled=arrow.dataset.step<0?shelf.scrollLeft<=1:shelf.scrollLeft>=max-1;
    }
  }
  function revealVolume(shelf){
    const active=shelf.querySelector('.is-selected');
    if(active)shelf.scrollLeft=active.offsetLeft+(active.offsetWidth-shelf.clientWidth)/2;
  }
  function positionShelf(previous){
    const shelf=root.querySelector('.story-shelf');
    if(!shelf)return;
    if(previous!=null)shelf.scrollLeft=previous;
    else revealVolume(shelf);
    shelf.onscroll=updateShelf;
    updateShelf();
  }
  function editionSwitch(){
    if(![GUIDE,DIGITAL_GUIDE].includes(m.bookId)||!hasDigitalGuide())return '';
    const id=m.bookId===GUIDE?DIGITAL_GUIDE:GUIDE;
    return `<div class="story-editions" role="group" aria-label="${e(tr('edition'))}">
      <strong>${e(tr(m.bookId===GUIDE?'paper':'digital'))}</strong>
      ${button('book',tr(id===GUIDE?'paper':'digital'),`data-book="${id}"`)}
    </div>`;
  }
  function library(){
    const b=m.book;
    return `<aside class="story-library story-card">
      <div class="story-book-cover" data-book="${e(b.id)}">
        ${b.series?`<span class="story-series">${e(b.series)} · ${e(tr('volume'))} ${e(b.volume)}</span>`:''}
        <span class="story-cover-title" lang="it">${e(b.title)}</span>
        <small>${e(b.author)}</small>
        <span class="story-book-readiness">${e(bookReadiness(b))}</span>
      </div>
      ${offlinePanel()}
      ${b.chapters.length?`<h2>${e(tr('chapters'))}</h2>
      <nav class="story-chapter-list" aria-label="${e(tr('chapters'))}">${b.chapters.map(c=>
        `<button type="button" data-story="chapter" data-number="${c.number}" class="story-chapter ${m.selected===c.number?'is-selected':''}" ${m.selected===c.number?'aria-current="page"':''}>
          <span class="story-chapter-number">${c.number}</span>
          <span class="story-chapter-copy"><span title="${e(c.title)}">${e(c.title)}</span><small>${e(tr(c.completed?'done':c.mode==='paper'?'paper':c.ready?'ready':'missing'))}</small></span>${c.completed?'✓':''}
        </button>`).join('')}</nav>`:''}
    </aside>`;
  }
  function passage(text){let n=0;return text.split(/(\s+)/).map(w=>/^\s+$/.test(w)||!w?e(w):`<span class="story-word" data-word="${n++}">${e(w)}</span>`).join('');}
  function selectedRange(){
    const passage=root?.querySelector('.story-passage'),selection=window.getSelection();
    if(!passage||!selection||selection.isCollapsed||!selection.rangeCount)return null;
    const range=selection.getRangeAt(0);
    if(!passage.contains(range.startContainer)||!passage.contains(range.endContainer))return null;
    const raw=range.toString(),text=raw.trim();if(!text)return null;
    const prefix=range.cloneRange();prefix.selectNodeContents(passage);prefix.setEnd(range.startContainer,range.startOffset);
    const start=prefix.toString().length+raw.length-raw.trimStart().length,end=start+text.length;
    if(section()?.text.slice(start,end)!==text)return null;
    return {text,start,end,key:`${section().id}:${start}:${end}`};
  }
  function rangeForSelection(){
    const selected=m?.selection,passage=root?.querySelector('.story-passage');
    if(!selected||!passage||section()?.text.slice(selected.start,selected.end)!==selected.text)return null;
    const walker=document.createTreeWalker(passage,NodeFilter.SHOW_TEXT),range=document.createRange();let offset=0,node,start=false;
    while((node=walker.nextNode())){
      const end=offset+node.textContent.length;
      if(!start&&selected.start<end){range.setStart(node,selected.start-offset);start=true;}
      if(start&&selected.end<=end){range.setEnd(node,selected.end-offset);return range;}
      offset=end;
    }
    return null;
  }
  function markSelection(){
    const range=rangeForSelection(),passage=root?.querySelector('.story-passage');
    if(window.CSS?.highlights&&window.Highlight){CSS.highlights.delete('story-selection');if(range)CSS.highlights.set('story-selection',new Highlight(range));}
    // Older browsers keep a word-level marker; the quoted selection remains exact.
    let offset=0;
    for(const node of passage?.childNodes||[]){
      const end=offset+node.textContent.length;
      if(node.nodeType===Node.ELEMENT_NODE){
        node.classList.toggle('is-selected',!!range&&!(window.CSS?.highlights&&window.Highlight)&&end>m.selection.start&&offset<m.selection.end);
        const mark=m.liveReply;
        node.classList.toggle('is-discussed',!!mark&&end>mark.start&&offset<mark.end);
      }
      offset=end;
    }
    positionSelectionToolbar();
  }
  function positionSelectionToolbar(){
    const popup=root?.querySelector('.story-selection');
    if(!popup||!m.selection)return;
    const rects=[...(rangeForSelection()?.getClientRects()||[])].filter(r=>r.width&&r.height);
    if(!rects.length)return;
    const viewport=window.visualViewport,left=(viewport?.offsetLeft||0)+8,top=(viewport?.offsetTop||0)+8;
    const right=left+(viewport?.width||innerWidth)-16;
    let bottom=top+(viewport?.height||innerHeight)-16;
    popup.style.maxWidth=Math.max(0,right-left)+'px';
    const width=popup.offsetWidth,first=rects[0],last=rects.at(-1);
    const x=Math.max(left,Math.min(last.left+(last.width-width)/2,right-width));
    const dock=root.querySelector('.story-floating-controls')?.getBoundingClientRect();
    if(dock&&x+width>dock.left&&dock.top-top>=230)bottom=Math.min(bottom,dock.top-8);
    // Keep the text and native selection handles reachable. On short screens
    // use the roomier side and let long replies scroll inside the popup.
    const gap=matchMedia('(pointer:coarse)').matches?20:10;
    const below=bottom-last.bottom-gap,above=first.top-top-gap;
    const under=below>=245||below>=above;
    const available=Math.min(bottom-top,Math.max(under?below:above,224));
    popup.style.maxHeight=Math.min(510,available)+'px';
    const height=popup.offsetHeight,y=under?last.bottom+gap:first.top-gap-height;
    popup.style.left=x+'px';
    popup.style.top=Math.max(top,Math.min(y,bottom-height))+'px';
    const input=popup.querySelector('#story-selection-question:focus');
    if(input&&input.offsetTop+input.offsetHeight>popup.scrollTop+popup.clientHeight){
      // A software keyboard can shrink the dialog while the question is focused.
      popup.scrollTop=input.offsetTop-56;
    }
  }
  function scheduleSelectionPosition(event){
    if(event?.type==='scroll'&&event.target.closest?.('.story-selection'))return;
    cancelAnimationFrame(selectionFrame);
    selectionFrame=requestAnimationFrame(()=>{positionFloating();positionSelectionToolbar();});
  }
  function selectionKey(action){return `selection:${m.selection?.key}:${action}`;}
  function selectionToolbar(){
    const disabled=m.recording||m.navigating?'disabled':'';
    return `<div class="story-selection-toolbar" role="group" aria-label="${e(tr('selected'))}">
      <button type="button" data-story="selection-toolbar-listen" class="story-primary" aria-label="${e(tr('listenItalian'))}" title="${e(tr('listenItalian'))}" ${disabled}>${icon('volume')} Italiano</button>
      ${translationButtons('selection-toolbar-translate',selectionKey('translate'),tr('translate'))}
      ${button('selection-toolbar-read',tr('selectedRead'),disabled)}
      ${button('selection-toolbar-explain',tr('explain').split(' ')[0],`aria-pressed="${m.selection.view==='explain'}" ${busy(selectionKey('explain'))?'disabled':disabled}`)}
      ${button('selection-toolbar-ask',tr('ask'),`aria-expanded="${m.selection.view==='ask'}" ${disabled}`)}
    </div>`;
  }
  function selectionQuestion(){
    const k=selectionKey('ask'),recording=recorder?.selection===m.selection;
    const label=recording?m.recording==='starting'?tr('starting'):tr('stopQuestion'):tr('askAloud');
    return `<form data-story-form="selection">
      <label class="story-visually-hidden" for="story-selection-question">${e(tr('selectedQuestion'))}</label>
      <textarea id="story-selection-question" rows="2" maxlength="2500" data-draft="${e(k)}" placeholder="${e(tr('askPlaceholder'))}" required>${e(m.drafts[k]||'')}</textarea>
      <div class="story-selection-submit">
        <button type="button" data-story="selection-record" class="${recording?'story-recording':''}" aria-label="${e(label)}" title="${e(label)}" ${busy(k)||m.recording==='starting'||recorder&&!recording?'disabled':''}>${icon(recording?'stop':'mic')} ${e(recording?ft('finish'):tr('speakQuestion'))}</button>
        ${recording?button('floating-cancel',ft('cancel')):`<button type="submit" class="story-primary" ${busy(k)||recorder?'disabled':''}>${icon('send')} ${e(ft('finish'))}</button>`}
      </div>
    </form>`;
  }
  function selectionPanel(){
    const selected=m.selection;
    const hint=`<p class="story-selection-hint">${e(tr('selectedHint'))}</p>`;
    if(!selected)return hint;
    const action=selected.view,k=selectionKey(action),result=m.results[k];
    const reply=busy(k)?`<p role="status">${e(tr('thinking'))}</p>`:result?`<div class="story-selection-result" data-selection-action="${action}">
      ${result.question?`<p>${e(result.question)}</p>`:''}${feedback(result,k)}</div>`:'';
    return `${hint}<section class="story-selection" role="dialog" aria-label="${e(tr('selected'))}">
      <div class="story-selection-heading">
        <blockquote lang="it" dir="auto">${e(selected.text)}</blockquote>
        <button type="button" data-story="selection-clear" title="${e(tr('selectedClear'))}" aria-label="${e(tr('selectedClear'))}">×</button>
      </div>
      ${selected.text.length>1500?`<p role="status">${e(tr('selectedShorter'))}</p>`:selectionToolbar()}
      ${action==='ask'?selectionQuestion():''}
      ${selected.error?`<p class="story-selection-error" role="alert">${e(selected.error)}</p>`:''}
      <div aria-live="polite">${reply}</div>
    </section>`;
  }
  function refreshSelectionPanel(){
    const slot=root?.querySelector('.story-selection-slot');
    // Cancelling a recording also re-enables controls outside the popup.
    if(!recorder&&!m.liveRequest&&root?.querySelector('[data-story="floating-cancel"]'))return draw();
    if(slot)slot.innerHTML=selectionPanel();
    markSelection();
    updateFloating();
  }
  function setSelection(selected){
    if(selected){cancelLiveTurn();m.liveReply=null;}
    if(recorder?.selection)cancelRecording();
    if(m.selection&&activeSpeechKey.includes('selection:'+m.selection.key+':'))stopTeacher();
    m.selection=selected;
  }
  function revealPhrase(rect){
    if(!rect)return;
    // The browser's visible viewport includes the space behind our floating controls.
    const dock=root.querySelector('.story-floating-controls')?.getBoundingClientRect();
    const bottom=dock&&rect.right>dock.left?dock.top:innerHeight;
    if(rect.top<0||rect.bottom>bottom-16)
      window.scrollBy({top:rect.top-bottom*.4,behavior:'instant'});
  }
  function captureSelection(){
    if(!live(generation)||m.chapter?.mode==='paper')return;
    const selected=selectedRange();
    if(selected){
      if(m.selection?.key!==selected.key){
        setSelection(selected);
        revealPhrase(rangeForSelection()?.getClientRects()[0]);
        refreshSelectionPanel();
      }
      return;
    }
    const selection=window.getSelection(),anchor=selection?.anchorNode;
    // Keep the pinned quote while its controls or question editor take focus.
    if(selection&&!selection.isCollapsed&&anchor&&!root.querySelector('.story-selection-slot')?.contains(anchor)&&!root.querySelector('.story-selection-slot')?.contains(document.activeElement)&&m.selection){setSelection(null);refreshSelectionPanel();}
  }
  function selectionChanged(){clearTimeout(selectionTimer);selectionTimer=setTimeout(captureSelection,100);}
  function selectionPointer(event){
    if(event.target.closest('.story-selection-slot button')){
      captureSelection();
      if(event.pointerType==='mouse'&&document.activeElement?.id!=='story-selection-question')event.preventDefault();
    }
  }
  function selectionPointerDown(event){
    selectionGesture=null;clearTimeout(selectionDismissTimer);
    if(!live(generation)||!m.selection||event.button>0)return;
    if(event.target.closest('.story-selection-slot,.story-selection-toolbar,[data-field="support"],.story-floating-controls'))return;
    const rects=[...(rangeForSelection()?.getClientRects()||[])].filter(rect=>rect.width&&rect.height),x=event.clientX,y=event.clientY;
    const inside=rects.some(rect=>x>=rect.left-2&&x<=rect.right+2&&y>=rect.top-2&&y<=rect.bottom+2);
    // Native touch handles sit just below the first/last selected text. A tap
    // there must not dismiss the selection before the learner can adjust it.
    const handles=rects.length&&[[rects[0].left,rects[0].bottom],[rects.at(-1).right,rects.at(-1).bottom]].some(([hx,hy])=>Math.hypot(x-hx,y-hy)<=18);
    selectionGesture={id:event.pointerId,x,y,when:performance.now(),token:generation,key:m.selection.key,insideSelection:!!(inside||handles),moved:false};
  }
  function selectionPointerMove(event){const g=selectionGesture;if(g?.id===event.pointerId&&Math.hypot(event.clientX-g.x,event.clientY-g.y)>8)g.moved=true;}
  function selectionPointerUp(event){
    const g=selectionGesture;selectionGesture=null;
    if(!g||g.id!==event.pointerId||g.moved||performance.now()-g.when>500)return;
    selectionDismissTimer=setTimeout(()=>{
      if(!live(g.token)||m.selection?.key!==g.key)return;
      const current=selectedRange();
      // Chrome sometimes retains an unchanged native range after a touch on
      // another word. Dismiss that stationary outside tap, while preserving
      // taps on selected text/handles and gestures that created a new range.
      if(current&&(g.insideSelection||current.key!==g.key))return;
      clearSelection();refreshSelectionPanel();
    },0);
  }
  function selectionPointerCancel(){selectionGesture=null;}
  function dismissOnEscape(event){
    if(event.key!=='Escape'||!m?.selection||event.isComposing)return;
    clearSelection();refreshSelectionPanel();
  }
  function clearSelection(){
    clearTimeout(selectionTimer);clearTimeout(selectionDismissTimer);selectionGesture=null;const range=selectedRange();if(range)window.getSelection()?.removeAllRanges();
    if(m)setSelection(null);if(window.CSS?.highlights)CSS.highlights.delete('story-selection');
  }
  async function readSelection(){
    const selected=m.selection,s=section();if(!selected||!s||recorder)return;
    const words=[...s.text.matchAll(/\S+/g)],index=words.findIndex(word=>word.index+word[0].length>selected.start&&word.index<selected.end);
    if(index>=0){
      await play(false,index);
      if(m?.selection!==selected)return;
      if(player&&!player.paused)clearSelection();
      else selected.error=m.error||m.audioMessage;
      refreshSelectionPanel();
    }
  }
  async function playFromWord(p,index,valid){
    p.pause();
    if(p.readyState<1){
      m.speechLoading=true;draw();
      try{await new Promise((resolve,reject)=>{
        const done=error=>{p.removeEventListener('loadedmetadata',ready);p.removeEventListener('error',failed);p.removeEventListener('emptied',cancelled);error?reject(error):resolve();};
        const ready=()=>done(),failed=()=>done(new Error(tr('error'))),cancelled=()=>done();
        p.addEventListener('loadedmetadata',ready,{once:true});p.addEventListener('error',failed,{once:true});p.addEventListener('emptied',cancelled,{once:true});
      });}catch(error){if(valid())throw error;return;}finally{if(valid())m.speechLoading=false;}
    }
    if(!valid())return;
    const available=timings.filter(word=>!Number.isFinite(p.duration)||word.start<p.duration);
    if(!available.length){m.audioMessage=tr('selectedUntimed');draw();return;}
    const target=available.reduce((best,word)=>Math.abs(word.index-index)<Math.abs(best.index-index)?word:best),words=section().text.match(/\S+/g)||[];
    m.audioMessage=target.index===index?'':tr('selectedNearby').replace('{word}',words[target.index]||target.text);
    // Seek on the source timeline, including for slower playback. Wait until
    // the browser confirms the position; a server without range support can
    // otherwise clamp currentTime to zero and start the wrong passage aloud.
    m.speechLoading=true;draw();
    const reached=await new Promise(resolve=>{
      let timer;
      const done=ok=>{clearTimeout(timer);p.removeEventListener('seeked',ready);p.removeEventListener('error',failed);p.removeEventListener('emptied',failed);resolve(ok);};
      const ready=()=>done(true),failed=()=>done(false);
      p.addEventListener('seeked',ready,{once:true});p.addEventListener('error',failed,{once:true});p.addEventListener('emptied',failed,{once:true});
      timer=setTimeout(failed,15000);
      try{p.currentTime=target.start;if(!p.seeking)ready();}catch{failed();}
    });
    if(!valid())return;
    m.speechLoading=false;
    if(!reached||Math.abs(p.currentTime-target.start)>.2){m.audioMessage=tr('selectedSeekFailed');draw();return;}
    draw();if(valid())try{followFrom(target.index);await p.play();}catch(error){if(valid()&&error.name!=='AbortError')throw error;}
  }
  async function selectedHelp(action,text,language=m.support){
    const selected=m.selection;if(!selected||selected.text.length>1500)return;
    selected.view=action;selected.error='';
    const cached=action==='translate'&&selected.translations?.[language];
    if(cached){
      pauseNarration();stopTeacher();m.results[selectionKey(action)]=cached;
      refreshSelectionPanel();
      if(state.data.settings.auto_speak&&state.data.settings.auto_translate)speakResult(cached,selectionKey(action));
      return;
    }
    return help(action==='translate'?'translate':'explain',{language,key:selectionKey(action),selectionKey:selected.key,selectedText:selected.text,...(text!==undefined?{text}:{})});
  }
  function lessonText(value){return Array.isArray(value)?value.join('\n'):typeof value==='string'?value:'';}
  function languageSelect(){return `<label class="story-language-select">${e(tr('support'))}<select data-field="support"><option value="fr" ${m.support==='fr'?'selected':''}>Français</option><option value="en" ${m.support==='en'?'selected':''}>English</option></select></label>`;}
  function historyPanel(){
    const history=m.chapter.history||[];
    return history.length?`<details class="story-paper-history"><summary>${e(tr('history'))} · ${history.length}</summary>${history.map(item=>`<article class="story-history-item ${item.role==='assistant'?'is-teacher':''}"><small>${e(tr(item.role==='assistant'?'teacher':'learner'))}</small><p>${e(item.content)}</p></article>`).join('')}</details>`:'';
  }
  function previousQuestions(){
    const questions=m.chapter.previous_questions||[];
    if(!questions.length)return '';
    return `<section class="story-card"><details class="story-paper-history story-previous-questions"><summary>${e(lt('previousQuestions'))} · ${questions.length}</summary><p>${e(lt('previousHint'))}</p>${questions.map(q=>{const a=m.answers[q.id],answer=typeof a==='string'?a:a?.answer||'';return `<article class="story-history-item" data-previous-question="${e(q.id)}"><p lang="it">${e(q.prompt)}</p><small>${e(tr('learner'))}</small><p>${e(answer)}</p>${a?.feedback?`<small>${e(tr('teacher'))}</small><p>${emphasis(a.feedback)}</p>`:''}</article>`;}).join('')}${button('notebook-chapter',tr('notebookChapter'),busy('notebook')?'disabled':'')}</details></section>`;
  }
  function notesPanel(){return `<section class="story-card story-paper-notes"><h2>${e(tr('notes'))}</h2><p>${e(tr('notesHint'))}</p><form data-story-form="notes"><label class="story-visually-hidden" for="story-notes">${e(tr('notes'))}</label><textarea id="story-notes" rows="6" maxlength="12000" data-draft="notes">${e(m.notes)}</textarea><button class="story-primary" ${busy('notes')?'disabled':''}>${e(tr(busy('notes')?'savingNotes':'saveNotes'))}</button><p class="story-notes-status" data-notes-status role="status">${e(m.savedMessage)}</p></form><div class="story-notebook-actions">${button('notebook-chapter',tr('notebookChapter'),busy('notebook')?'disabled':'')}${button('notebook-book',tr('notebookBook'),busy('notebook')?'disabled':'')}</div>${historyPanel()}</section>`;}
  function paperReader(){
    const c=m.chapter,s=section(),lesson=c.paper_lesson,support=lesson.support?.[m.support];
    return `<div class="story-reader-column story-paper-column"><section class="story-card story-reader story-paper-reader"><div class="story-reader-heading"><div><p class="story-eyebrow">${e(tr('paper'))} · ${e(tr('chapter'))} ${c.number} · B1+ / B2</p><h2>${e(c.title)}</h2></div>${languageSelect()}</div>${guidePanel()}<div class="story-paper-instruction"><h3>${e(tr('paperTitle'))}</h3><p>${e(tr('paperIntro'))}</p><small>${e(tr('editionNote'))}</small>${button('lesson-play',gt('instruction'),'class="story-text-button" data-lesson-part="instructions"')}</div><section class="story-paper-before"><h3>${e(tr('beforeReading'))}</h3><p lang="it">${e(lessonText(lesson.pre_read))}</p>${button('lesson-play',gt('before'),'class="story-text-button" data-lesson-part="pre_read"')}</section><details class="story-paper-context"><summary>${e(tr('afterReading'))}</summary><small>${e(tr('lessonNotes'))}</small><p lang="it">${e(lessonText(lesson.context))}</p>${button('lesson-play',gt('context'),'class="story-text-button" data-lesson-part="context"')}${support?`<p class="story-paper-support" lang="${e(m.support)}">${e(lessonText(support))}</p>${button('lesson-play',gt('support'),'class="story-text-button" data-lesson-part="support"')}`:''}<h3>${e(tr('languageFocus'))}</h3><p lang="it">${e(lessonText(lesson.language_focus))}</p>${button('lesson-play',gt('language'),'class="story-text-button" data-lesson-part="language_focus"')}</details><div class="story-read-aloud"><div><h3>${e(tr('yourTurn'))}</h3><p>${e(tr('paperReadHint'))}</p></div>${button('record',tr(m.recording==='starting'?'starting':m.recording?'stopRecord':'record'),`${m.recording==='starting'||busy('read:'+s.id)?'disabled':''} class="${m.recording?'story-recording':''}"`)}<small>${e(tr('paperRecordNote'))}</small>${busy('read:'+s.id)?`<p role="status">${e(tr('thinking'))}</p>`:''}${feedback(m.results['read:'+s.id],'read:'+s.id)}</div></section><section class="story-card story-checkpoint"><p class="story-eyebrow">${e(tr('checkpoint'))}</p>${languageLesson()?`<p class="story-language-practice-hint">${e(lt('practiceHint'))}</p>`:''}${s.questions.map(q=>question(q,'section')).join('')}<div class="story-discussion"><h3>${e(tr('discuss'))}</h3><form data-story-form="discuss"><label class="story-visually-hidden" for="story-discuss">${e(tr('discuss'))}</label><textarea id="story-discuss" rows="3" maxlength="2500" data-draft="discuss:${s.id}" placeholder="${e(tr('discussionHint'))}" required>${e(m.drafts['discuss:'+s.id]||'')}</textarea><button ${busy('discuss:'+s.id)?'disabled':''}>${e(tr(busy('discuss:'+s.id)?'thinking':'send'))}</button></form>${button('discuss-record',tr(recorder?.action==='discuss'?'stopRecord':'speakDiscussion'),busy('discuss:'+s.id)?'disabled':'')}${feedback(m.results['discuss:'+s.id],'discuss:'+s.id)}</div></section>${notesPanel()}<section class="story-card story-chapter-finish"><p class="story-eyebrow">${e(tr('finish'))}</p>${c.questions.map(q=>question(q,'chapter')).join('')}${m.completed?`<p class="story-success">${e(tr('chapterDone'))}</p>`:button('complete-paper',tr('completeChapter'),'class="story-primary"')}</section></div>`;
  }
  const guideCast=()=>m.bookId===DIGITAL_GUIDE&&m.offline?.voices?.includes('cast');
  function singleVoice(){
    const saved=stored('singleVoice.'+bookKey(),'');
    if(saved==='teacher'||saved!=='cast'&&m.offline?.voices?.includes(saved))return saved;
    return hasRecording()?'auto':m.offline?.voices?.find(id=>id!=='cast')||'teacher';
  }
  function narratorControl(){
    const automatic=autoVoice();
    const toggle=guideCast(),autoCast=toggle&&!hasRecording()&&m.offline.narrator==='cast';
    const enabled=toggle&&(m.voice==='cast'||m.voice==='auto'&&autoCast);
    const control=toggle?`<label class="story-check story-characters"><input type="checkbox" data-field="characters" ${enabled?'checked':''}>${e(tr('characters'))}</label>`:'';
    if(enabled)return control;
    const choices=autoCast?[]:[['auto',narratorNames[m.voice]===automatic?tr('auto'):automatic]];
    for(const id of m.offline?.voices||[]){
      if(toggle&&id==='cast')continue;
      const label=narratorNames[id];
      if(label&&(label!==automatic||m.voice===id))choices.push([id,label]);
    }
    choices.push(['teacher',tr('teacherVoice')]);
    if(m.voice!=='auto'&&narratorNames[m.voice]&&!choices.some(([id])=>id===m.voice))
      choices.push([m.voice,narratorNames[m.voice]]);
    const options=choices.map(([id,label])=>`<option value="${id}" ${m.voice===id?'selected':''}>${e(label)}</option>`).join('');
    return control+`<label>${e(tr('narration'))}<select data-field="voice">${options}</select></label>`;
  }
  const readingRates=[.75,.85,.9,.95,1,1.05,1.1,1.2];
  function paceControl(){
    if(!narratedBook())return `<label class="story-check"><input type="checkbox" data-field="slow" ${m.slow?'checked':''}>${e(tr('slow'))}</label>`;
    return `<label class="story-pace">${e(tr('pace'))}<select data-field="pace">
      ${readingRates.map(rate=>`<option value="${rate}" ${m.pace===rate?'selected':''}>${rate}×</option>`).join('')}
    </select></label>`;
  }
  function listenToolbar(){
    return `<div class="story-listen-toolbar">
      <div class="story-narration">${narratorControl()}</div>
      ${paceControl()}
      <div class="story-reading-modes">
        <label class="story-check"><input type="checkbox" data-field="auto-continue" ${m.continuous?'checked':''}>${e(tr('continuous'))}</label>
        <label class="story-check" title="${e(tr('liveHint'))}"><input type="checkbox" data-field="live" aria-describedby="story-live-hint" ${m.liveMode?'checked':''}>${e(tr('live'))}</label>
      </div>
      ${player?button('repeat',tr('fromStart'),m.speechLoading||m.recording?'disabled':''):''}
    </div><p id="story-live-hint" ${m.liveMode?'':'hidden'}>${e(tr('liveHint'))}</p><p class="story-voice-roles">${e(voiceRoles())}</p>`;
  }
  function exerciseItems(scope){
    return scope==='chapter'?m.chapter.questions:section().questions;
  }
  function openExercise(scope,qid,speak=false){
    if(recorder?.action==='live')cancelLiveTurn();
    if(m.recording||m.navigating)return;
    const items=exerciseItems(scope),q=qid?items.find(item=>item.id===qid):items[0];
    if(!q)return;
    pauseNarration();stopTeacher();clearSelection();
    m.atEnd=false;m.dockOpen=false;m.liveReply=null;
    speak=speak||m.liveMode;
    if(m.guide)askGuideQuestion(scope,speak,q.id);
    else{
      m.exercise={scope,qid:q.id};draw();
      if(speak)speakQuestion(q);
    }
    const panel=root.querySelector(`#story-exercise-${scope}`);
    panel?.querySelector('[aria-pressed="true"]')?.focus({preventScroll:true});
    panel?.scrollIntoView({block:'start',behavior:'instant'});
  }
  function toggleExercises(scope){
    if(m.exercise?.scope!==scope)return openExercise(scope,null,!!m.guide&&state.data.settings.auto_speak);
    if(m.guide?.stage==='question'||m.guide?.stage==='feedback')m.guide=null;
    stopTeacher();m.exercise=null;draw();
    root.querySelector(`[data-story="questions-toggle"][data-scope="${scope}"]`)?.focus({preventScroll:true});
  }
  function exercises(scope){
    const items=exerciseItems(scope);
    if(!items.length)return '';
    const chapter=scope==='chapter',id='story-exercise-'+scope;
    const index=m.exercise?.scope===scope?items.findIndex(q=>q.id===m.exercise.qid):-1;
    const title=tr(chapter?'chapterQuestions':'pageQuestions'),disabled=m.recording||m.navigating?'disabled':'';
    const header=`<button type="button" class="story-exercise-toggle" data-story="questions-toggle" data-scope="${scope}" aria-expanded="${index>=0}" aria-controls="${id}" ${disabled}>
      <span>${e(title)}</span><small>${items.filter(answered).length} / ${items.length}</small>
    </button>`;
    if(index<0)return header+`<div id="${id}" hidden></div>`;
    const steps=items.map((q,i)=>{
      const label=ft('question')+' '+(i+1)+(answered(q)?' · '+tr('done'):'');
      return button('question-select',String(i+1)+(answered(q)?' ✓':''),
        `data-question="${e(q.id)}" data-scope="${scope}" aria-pressed="${index===i}" aria-label="${e(label)}" title="${e(q.prompt)}" ${disabled}`);
    }).join('');
    const next=items[index+1],canRead=!chapter&&!pageDestination(1).disabled;
    return header+`<div id="${id}" class="story-exercise">
      <div class="story-question-steps" role="group" aria-label="${e(title)}">${steps}</div>
      ${languageLesson()?`<p class="story-language-practice-hint">${e(lt('practiceHint'))}</p>`:''}
      ${question(items[index],scope)}
      ${inlineGuide()?guidePanel():''}
      <div class="story-exercise-actions">
        ${next&&!m.guide?button('question-next',tr('nextQuestion'),`data-question="${e(next.id)}" data-scope="${scope}" ${disabled}`):''}
        ${canRead?button('end-continue',pageDestination(1).label,`class="story-primary" ${disabled}`):''}
      </div>
    </div>`;
  }
  function rememberPanel(event){
    const panel=event.target.dataset.storyPanel;
    if(panel&&m){
      if(event.target.open)m.expanded.add(panel);
      else m.expanded.delete(panel);
    }
  }
  function practicePanel(name,label,content){
    return `<details class="story-extra story-${name}" data-story-panel="${name}" ${m.expanded.has(name)?'open':''}>
      <summary>${e(label)}</summary>${content}
    </details>`;
  }
  function reader(){
    const c=m.chapter,s=section();
    if(m.chapterLoading)return `<div class="story-card story-empty" role="status">${e(tr('loading'))}</div>`;
    if(!c||!s)return `<div class="story-card story-empty"><h2>${e(m.book.title)}</h2><p>${e(m.chapterError||(m.book.chapters.length?tr('missing'):tr('emptyHint')))}</p>${button(m.chapterError?'retry-chapter':'import-toggle',tr(m.chapterError?'retry':'load'),'class="story-primary"')}</div>`;
    if(c.mode==='paper')return paperReader();
    const completed=m.completedSections.includes(s.id),all=c.sections.every(x=>m.completedSections.includes(x.id)),last=m.active===c.sections.length-1;
    const practice=`<div class="story-read-aloud">
      <p>${e(tr('readHint'))}</p>
      ${button('record',tr(m.recording==='starting'?'starting':m.recording?'stopRecord':'record'),`${m.recording==='starting'||busy('read:'+s.id)?'disabled':''} class="${m.recording?'story-recording':''}"`)}
      <small>${e(tr('recordNote'))}</small>
      ${busy('read:'+s.id)?`<p role="status">${e(tr('thinking'))}</p>`:''}${feedback(m.results['read:'+s.id],'read:'+s.id)}
    </div>`;
    const discussion=`<div class="story-discussion">
      <form data-story-form="discuss">
        <label class="story-visually-hidden" for="story-discuss">${e(tr('discuss'))}</label>
        <textarea id="story-discuss" rows="3" maxlength="2500" data-draft="discuss:${s.id}" placeholder="${e(tr('discussionHint'))}" required>${e(m.drafts['discuss:'+s.id]||'')}</textarea>
        <button ${busy('discuss:'+s.id)?'disabled':''}>${e(tr(busy('discuss:'+s.id)?'thinking':'send'))}</button>
      </form>
      ${button('discuss-record',tr(recorder?.action==='discuss'?'stopRecord':'speakDiscussion'),busy('discuss:'+s.id)?'disabled':'')}
      ${feedback(m.results['discuss:'+s.id],'discuss:'+s.id)}
    </div>`;
    return `<div class="story-reader-column">
      <section class="story-card story-reader">
        <div class="story-reader-heading"><div><p class="story-eyebrow">${e(tr('chapter'))} ${c.number}${originalLinks(c)}</p><h2>${e(c.title)}</h2></div>${languageSelect()}</div>
        ${dubbedEpisodes(c)}
        ${inlineGuide()?'':guidePanel()}
        <div class="story-progress-label"><span>${e(pagePosition())}</span><span>${m.completedSections.length} / ${c.sections.length} ${e(tr('progress'))}</span></div>
        <progress value="${m.completedSections.length}" max="${c.sections.length}" aria-label="${e(tr('progress'))}"></progress>
        ${listenToolbar()}
        ${c.source?.transcript_kind==='automatic'?`<p class="story-transcript-note">${e(tr('automaticTranscript'))}</p>`:''}
        <div class="story-passage ${player&&!player.paused?'is-speaking':''}" data-section-id="${e(s.id)}" lang="it" aria-label="${e(tr('read'))}" tabindex="0">${passage(s.text)}</div>
        <div class="story-selection-slot">${selectionPanel()}</div>
        <p class="story-audio-status" role="status">${e(m.audioMessage)}${m.timing?`<br>${e(tr(m.timing==='unavailable'?'untimed':m.timing))}`:''}</p>
        <div class="story-help-buttons">${translationButtons('translate','translate:'+s.id,tr('pageTranslate'))}${button('explain',tr('explain'),busy('explain:'+s.id)?'disabled':'')}</div>
        ${busy('translate:'+s.id)||busy('explain:'+s.id)?`<p role="status">${e(tr('thinking'))}</p>`:''}
        ${feedback(m.results['translate:'+s.id],'translate:'+s.id)}${feedback(m.results['explain:'+s.id],'explain:'+s.id)}
        <details class="story-audio-import"><summary>${e(tr('addAudio'))}</summary><p>${e(tr('audioHint'))}</p><form data-story-form="audio-import"><input type="file" accept=".wav,.mp3,audio/wav,audio/mpeg" data-field="audio-file" aria-label="${e(tr('addAudio'))}">${m.audioFiles[s.id]?.audio?`<small>${e(m.audioFiles[s.id].audio.name)}</small>`:''}<label>${e(tr('timing'))}<input type="file" accept=".json" data-field="timing-file"></label><small>${e(tr('timingHint'))}</small><button ${busy('upload:'+s.id)?'disabled':''}>${e(tr('load'))}</button></form></details>
        ${source(c.source)}
      </section>
      <section class="story-card story-checkpoint story-exercises">
        ${exercises('section')}
        ${practicePanel('practice',tr('yourTurn'),practice)}
        ${practicePanel('talk',tr('discuss'),discussion)}
        ${narratedBook()?practicePanel('notes',tr('notes'),notesPanel()):''}
        <div class="story-section-navigation">${button('complete-section',tr(completed?'sectionDone':'completeSection'),`class="story-primary" ${completed?'disabled':''}`)}</div>
      </section>
      ${last||all?`<section class="story-card story-chapter-finish story-exercises">
        ${exercises('chapter')}
        ${m.completed?`<p class="story-success">${e(tr('chapterDone'))}</p>`:`${!all?`<p>${e(tr('finishSections'))}</p>`:''}${button('complete-chapter',tr('completeChapter'),`class="story-primary" ${!all?'disabled':''}`)}`}
      </section>`:''}
      ${previousQuestions()}
    </div>`;
  }
  function guideQuestion(){
    const g=m.guide;if(!g)return null;
    return (g.scope==='chapter'?m.chapter.questions:section().questions).find(q=>q.id===g.qid);
  }
  function answered(q){const a=m.answers[q.id];return !!(typeof a==='string'?a:a?.answer||'').trim();}
  function guideParts(spoken=true){
    const g=m.guide;if(!g)return [{text:gt('welcome').replace('{teacher}',teacherInfo().name).replace('{chapter}',m.chapter.number),language:m.support},{text:gt(m.chapter.mode==='paper'?'paper':'reading'),language:m.support}];
    const parts=[],add=(text,language=m.support)=>{if(text)parts.push({text,language});};
    if(g.stage==='reading'){
      if(g.intro)add(gt('welcome').replace('{teacher}',teacherInfo().name).replace('{chapter}',m.chapter.number));
      add(m.continuous?copy.continuousGuide[m.support==='en'?1:0]:gt(m.chapter.mode==='paper'?'paper':!g.intro&&languageLesson()?'nextReading':'reading'));
      if(m.chapter.mode==='paper')add(lessonText(m.chapter.paper_lesson.pre_read),'it');
    }else if(g.stage==='question'){if(g.reflection)add(gt('reflection'));add(guideQuestion()?.prompt,'it');if(!m.liveMode)add(gt('wait'));}
    else {if(g.stage==='feedback'){const result=m.results['answer:'+g.qid]||savedFeedback(m.answers[g.qid]);if(result?.text){if(spoken)parts.push(...resultSpeechParts(result));else add(result.text,result.language||m.support);}}add(gt(g.stage==='section-end'?'sectionEnd':g.stage));}
    return parts;
  }
  function updateSpeechButtons(){
    const playing=audioPlayer.active&&!audioPlayer.paused&&audioPlayer.phase!=='blocked';
    for(const b of root.querySelectorAll('[data-story="feedback-play"],[data-story="transcript-play"],[data-story="selection-toolbar-listen"]')){
      const key=b.dataset.story==='transcript-play'?'heard:'+b.dataset.parent:b.dataset.result||selectionKey('listen');
      b.classList.toggle('is-playing',playing&&activeSpeechKey===key);
    }
  }
  function speakQuestion(q){
    speakParts([{text:q.prompt,language:'it'}],'question:'+q.id,{qid:q.id});
  }
  function speakGuide(){
    speakParts(guideParts(),'guide',m.guide?.stage==='question'?{qid:m.guide.qid}:null);
  }
  function speakParts(parts,key='',prompt=null){
    if(recorder)return;pauseNarration();stopTeacher();const teacher=state.data.settings.teacher;
    activeSpeechKey=key;
    m.livePrompt=document.hidden?null:prompt;
    for(const part of parts)for(const text of speechChunks(part.text))audioPlayer.enqueue({text,language:part.language||m.support,teacher});
  }
  function inlineGuide(){
    return m.chapter.mode!=='paper'&&m.exercise&&m.exercise.qid===m.guide?.qid;
  }
  function guidePanel(){
    const g=m.guide,stage=g?.stage||'idle',parts=g||m.chapter.mode==='paper'?guideParts(false):[];
    const inline=inlineGuide();
    let message=parts.map(p=>`<p lang="${e(p.language)}">${emphasis(p.text)}</p>`).join('');
    if(inline){
      // The exercise itself already has the prompt and the two answer controls.
      const k='answer:'+g.qid;
      message=stage==='feedback'?feedback(m.results[k]||savedFeedback(m.answers[g.qid]),k)
        :g.reflection?e(gt('reflection')):'';
    }
    let actions=button('guide-start',gt('start'),'class="story-primary"');
    if(g){
      const disabled=m.recording||m.busy.size?'disabled':'';
      if(stage==='reading')actions=button('guide-question',gt('ready'),disabled);
      else if(stage==='question')actions=inline?'':button('guide-write',gt('write'),disabled)+button('guide-answer',recorder?.qid===g.qid?tr('stopRecord'):gt('answer'),recorder?.qid===g.qid?'':disabled);
      else if(stage==='done')actions='';
      else actions=button('guide-next',stage==='finish'?tr('completeChapter'):gt('next'),`class="story-primary" ${disabled}`);
      actions+=button('guide-replay',gt('replay'),m.recording?'disabled':'')+button('guide-stop',gt('stop'));
    }
    return `<section class="story-guide" aria-label="${e(gt('title'))}" data-guide-stage="${stage}"><p class="story-eyebrow">${e(gt('title'))} · ${e(teacherInfo().name)}</p><div class="story-guide-message" aria-live="polite">${message}</div><div class="story-guide-actions">${actions}</div></section>`;
  }
  function startGuide(){pauseNarration();stopTeacher();cancelRecording();m.exercise=null;m.atEnd=false;m.guide={stage:'reading',scope:'section',qid:null,intro:true};draw();speakParts(guideParts());}
  function focusQuestion(){const q=guideQuestion();if(!q)return;const input=root.querySelector(`[data-draft="answer:${CSS.escape(q.id)}"]`);input?.scrollIntoView({block:'center',behavior:'smooth'});input?.focus({preventScroll:true});}
  function askGuideQuestion(scope='section',speak=true,qid=null){
    if(!m.guide)return;
    const questions=exerciseItems(scope),q=questions.find(q=>qid?q.id===qid:!answered(q));
    m.atEnd=false;
    m.exercise=q?{scope,qid:q.id}:null;
    const unfinished=m.chapter.sections.some(page=>!m.completedSections.includes(page.id));
    const done=scope==='section'?'section-end':unfinished?'review':'finish';
    m.guide={stage:q?'question':done,scope,qid:q?.id||null,reflection:scope==='chapter'&&q===questions[0]};draw();
    if(speak)speakGuide();
    if(m.chapter.mode!=='paper'&&!qid)
      root.querySelector(q?'.story-question.is-guided':'.story-guide')?.scrollIntoView({block:'start',behavior:'instant'});
  }
  async function nextGuide(){
    const g=m.guide;if(!g)return;
    if(g.stage==='feedback')return askGuideQuestion(g.scope);
    if(g.stage==='review'){
      const index=m.chapter.sections.findIndex(page=>!m.completedSections.includes(page.id));
      if(index<0)return askGuideQuestion('chapter');
      move(index-m.active,true);m.guide={stage:'reading',scope:'section',qid:null};
      draw();speakParts(guideParts());return;
    }
    if(g.stage==='section-end'){
      if(!m.completedSections.includes(section().id))m.completedSections.push(section().id);
      const token=generation,c=m.chapter;if(!await saveProgress()||!live(token)||m.chapter!==c||m.guide!==g)return;
      const remaining=m.chapter.sections.findIndex((s,i)=>i>m.active&&!m.completedSections.includes(s.id));
      const next=remaining>=0?remaining:m.chapter.sections.findIndex(s=>!m.completedSections.includes(s.id));
      if(next>=0){move(next-m.active,true);m.guide={stage:'reading',scope:'section',qid:null};draw();speakParts(guideParts());}
      else askGuideQuestion('chapter');
    }else if(g.stage==='finish'){
      const completed=m.completed;m.completed=true;const token=generation,c=m.chapter,saved=await saveProgress();
      if(!live(token)||m.chapter!==c)return;if(!saved){m.completed=completed;draw();return;}if(m.guide!==g)return;
      m.book.chapters.find(c=>c.number===m.chapter.number).completed=true;m.guide={stage:'done'};draw();speakParts(guideParts());
    }
  }
  function speakLessonPart(part){
    const lesson=m.chapter.paper_lesson;if(!lesson)return;
    const text=part==='instructions'?gt('paper'):part==='support'?lessonText(lesson.support?.[m.support]):lessonText(lesson[part]);
    speakParts([{text,language:['instructions','support'].includes(part)?m.support:'it'}]);
  }
  function draw(){
    if(!live(generation))return;
    const nativeSelection=selectedRange();if(nativeSelection&&m.selection?.key!==nativeSelection.key)setSelection(nativeSelection);
    const active=document.activeElement,field=root.contains(active)&&active.matches('input,textarea,select')?active:null;
    const selector=field?(field.dataset.draft?`[data-draft="${CSS.escape(field.dataset.draft)}"]`:field.dataset.field?`[data-field="${CSS.escape(field.dataset.field)}"]`:field.id?`#${CSS.escape(field.id)}`:null):null;
    const selection=field&&typeof field.selectionStart==='number'?[field.selectionStart,field.selectionEnd,field.selectionDirection]:null,scroll=field?.scrollTop;
    const shelfLeft=root.querySelector('.story-shelf')?.scrollLeft;
    const chapterList=root.querySelector('.story-chapter-list'),chapterScroll=chapterList?{left:chapterList.scrollLeft,top:chapterList.scrollTop}:null;
    root.innerHTML=`<div class="story-root" data-verbatim><header class="story-header"><div><p class="story-eyebrow">LEGGIAMO INSIEME</p><h1>${e(tr('title'))}</h1><p>${e(tr('intro'))}</p></div>${button('import-toggle',tr('import'),m.book?'class="story-text-button"':'class="story-text-button" disabled')}</header>${m.error?`<div class="story-error" role="alert">${e(m.error)}${!m.book?button('retry',tr('retry')):''}</div>`:''}${m.saveError?`<div class="story-error">${e(tr('saveError'))}${button('save',tr('save'))}</div>`:''}${bookChooser()}${editionSwitch()}${m.importOpen?importer():''}${m.loading?`<div class="story-card story-empty" role="status">${e(tr('loading'))}</div>`:m.book?`<div class="story-layout">${library()}${reader()}</div>`:''}${floatingControls()}</div>`;
    const replacement=selector&&root.querySelector(selector);if(replacement){replacement.focus({preventScroll:true});if(selection)replacement.setSelectionRange(...selection);replacement.scrollTop=scroll;}
    positionShelf(shelfLeft);
    const list=root.querySelector('.story-chapter-list');if(list&&chapterScroll){list.scrollLeft=chapterScroll.left;list.scrollTop=chapterScroll.top;}
    markSelection();if(nativeSelection&&!field&&m.selection?.key===nativeSelection.key){const range=rangeForSelection();if(range){const selection=window.getSelection();selection.removeAllRanges();selection.addRange(range);}}
    wordIndex=-1;highlight();updateFloating();updateSpeechButtons();
    dockObserver?.disconnect();const dock=root.querySelector('.story-floating-controls');if(dock&&window.ResizeObserver){dockObserver=new ResizeObserver(positionFloating);dockObserver.observe(dock);}
  }
  function stopTeacher(){teacherTicket++;cancelLiveTurn();audioPlayer.stop();}
  function pauseNarration(){
    speechTicket++;cancelAnimationFrame(frame);
    player?.pause();if(m){m.speechLoading=false;m.seekWord=null;}
    updateNarration();
  }
  function updateNarration(){
    if(!root||!m)return;
    root.querySelector('.story-passage')?.classList.toggle('is-speaking',!!player&&!player.paused);
    highlight();updateFloating();
  }
  function speakResult(result,key=''){
    if(!result?.text||recorder)return;
    // A mobile autoplay block needs a synchronous retry of the existing audio.
    if(key&&key===activeSpeechKey&&audioPlayer.phase==='blocked')return audioPlayer.resumePlayback();
    speakParts(resultSpeechParts(result),key);
  }
  function stopAudio(){
    speechTicket++;teacherTicket++;cancelLiveTurn();cancelAnimationFrame(frame);
    if(player){player.onplay=player.onplaying=player.onpause=player.onended=player.onerror=null;player.pause();player.removeAttribute('src');player.load();player=null;}
    timings=[];wordIndex=-1;followY=null;
    if(m){m.liveReply=null;m.atEnd=false;m.speechLoading=false;m.seekWord=null;m.resumeWord=null;m.resumeUntimed=false;m.audioMessage='';m.timing='';m.narration='';}
  }
  // Follow from the first Listen or an explicit seek. Once the learner
  // scrolls independently, even a pause/resume leaves their position alone.
  let followY=null;
  function followWord(word){
    if(followY===null||!word||m.selection||m.dockOpen)return;
    if(Math.abs(scrollY-followY)>2){followY=null;return;}
    const rect=word.getBoundingClientRect(),dock=root.querySelector('.story-floating-controls')?.getBoundingClientRect();
    const bottom=dock&&rect.right>dock.left?dock.top:innerHeight;
    if(rect.top<8||rect.bottom>bottom-14){
      window.scrollBy({top:rect.top-Math.max(16,bottom*.18),behavior:'instant'});
      followY=scrollY;
    }
  }
  function followFrom(index){
    followY=scrollY;
    followWord(root.querySelector(`[data-word="${index}"]`));
  }
  function highlight(){
    if(!root)return;
    const time=player&&!player.paused&&!player.seeking?player.currentTime:-1;
    let low=0,high=timings.length;
    while(low<high){const mid=(low+high)>>>1;if(timings[mid].start<=time)low=mid+1;else high=mid;}
    const word=timings[low-1],next=timings[low];
    // Hold across very short gaps between consecutive words, never across an unmatched word or a pause.
    const index=word&&(time<word.end||next?.index===word.index+1&&next.start-word.end<=.08)?word.index:-1;
    if(index!==wordIndex){root.querySelectorAll('.story-word.is-current').forEach(w=>{w.classList.remove('is-current');w.removeAttribute('aria-current');});if(index>=0){const w=root.querySelector(`[data-word="${index}"]`);w?.classList.add('is-current');w?.setAttribute('aria-current','true');followWord(w);}wordIndex=index;}
    if(timings.length&&player&&!player.paused){cancelAnimationFrame(frame);frame=requestAnimationFrame(highlight);}
  }
  function finishPage(){
    m.atEnd=true;
    const free=!m.selection&&!m.dockOpen&&!m.exercise&&!m.busy.size&&!recorder
      &&!document.activeElement?.matches('textarea,input[type="text"]');
    if(m.continuous&&free&&!pageDestination(1).disabled){
      void navigatePage(1,true);return;
    }
    draw();
    if(!m.continuous&&free&&(m.liveMode||state.data.settings.auto_speak))
      speakParts([{text:breakPrompt(),language:m.support}],'page-break',{});
  }
  async function play(repeat=false,startWord=null,reuse=null){
    if(!section()||recorder||m.navigating||m.chapter.mode==='paper')return;
    if(m.speechLoading&&!player){if(Number.isInteger(startWord))m.seekWord=startWord;return;}
    stopTeacher();m.lastTeacherContext=null;m.liveReply=null;
    if(m.continuous||m.liveMode){
      m.dockOpen=false;m.exercise=null;
      if(m.guide)m.guide={stage:'reading',scope:'section',qid:null};
    }
    if(m.atEnd){m.atEnd=false;draw();}
    if(player){
      const token=generation,ticket=++speechTicket;
      if(Number.isInteger(startWord)){const p=player;narrationTicket=teacherTicket;return playFromWord(p,startWord,()=>live(token)&&player===p&&ticket===speechTicket);}
      if(repeat)player.currentTime=0;else if(!player.paused){player.pause();draw();return;}
      const p=player;m.audioMessage='';narrationTicket=teacherTicket;draw();
      if(repeat||p.ended)followFrom(0);
      try{await p.play();}catch(error){if(player===p&&error.name!=='AbortError')throw error;}return;
    }
    const resumeWord=!repeat&&startWord==null?m.resumeWord:null;
    const resumeUntimed=!repeat&&startWord==null&&m.resumeUntimed;
    stopAudio();audioPlayer.stop();const token=generation,ticket=speechTicket,c=m.chapter,s=section();
    m.speechLoading=true;m.seekWord=startWord;m.error='';draw();
    try{
      const r=await request('/api/story/speech',{book_id:m.bookId,chapter:c.number,section_id:s.id,slow:m.slow,voice:m.voice});
      if(!live(token)||ticket!==speechTicket||m.chapter!==c||section()?.id!==s.id)return;
      if(!r.url||!/^\/(audio|story-audio)\/[a-f0-9]{64}\.wav$/.test(r.url))throw Error(tr('error'));
      const tokens=s.text.match(/\S+/g)||[];
      timings=[];
      if(r.timing==='aligned'&&Array.isArray(r.words))for(const w of r.words){
        if(w&&Number.isInteger(w.index)&&w.index>=0&&w.index<tokens.length&&w.text===tokens[w.index]&&/[\p{L}\p{N}]/u.test(w.text)
            &&Number.isFinite(w.start)&&Number.isFinite(w.end)&&w.start>=0&&w.end>w.start
            &&(!timings.length||w.index>timings.at(-1).index&&w.start>=timings.at(-1).end-.01))timings.push(w);
      }
      m.timing=timings.length?(['piper-phonemes','kokoro-phonemes'].includes(r.timing_source)?'timed':'aligned'):'unavailable';m.narration=r.narration||'';player=reuse||new Audio(r.url);const p=player;if(reuse)p.src=r.url;
      m.baseRate=r.playback_rate||1;
      p.preservesPitch=true;
      p.playbackRate=m.baseRate*m.pace;
      p.onplay=p.onpause=()=>{if(live(token)&&player===p)updateNarration();};
      p.onplaying=()=>{
        p.onplaying=null;
        if(!live(token)||player!==p||!hasNextPage()||r.narration==='imported')return;
        if(!m.book.series&&r.narration!=='cast')return;
        // Ask the computer to prepare just the next page. No audio is sent
        // to the phone until the learner actually turns the page.
        if(m.voice==='auto'&&m.offline?.ready)return;
        const next=c.sections[m.active+1];
        void request('/api/story/speech',{book_id:m.bookId,chapter:c.number,section_id:next.id,
          voice:m.voice,slow:m.slow}).catch(()=>{}); // Normal play can retry and show errors.
      };
      p.onended=()=>{
        if(live(token)&&player===p&&p.ended&&narrationTicket===teacherTicket)finishPage();
      };
      p.onerror=()=>{if(live(token)&&player===p){stopAudio();m.error=tr('error');draw();}};
      // Only a narrator change can fall back to the top of the page.
      // An explicit “Read from here” still requires a reliable word position.
      const requestedWord=m.seekWord??(timings.length?resumeWord:null);
      if(m.seekWord==null&&(resumeUntimed||!timings.length&&Number.isInteger(resumeWord)))m.audioMessage=tr('restartPage');
      m.seekWord=null;m.speechLoading=false;draw();narrationTicket=teacherTicket;
      if(Number.isInteger(requestedWord))await playFromWord(p,requestedWord,()=>live(token)&&player===p&&ticket===speechTicket);else{followFrom(0);await p.play();}
    }catch(error){
      if(live(token)&&ticket===speechTicket){
        m.speechLoading=false;
        if(error.name==='NotAllowedError')m.audioMessage=tr('tapResume');
        else m.error=error.message;
        draw();
      }
    }
  }
  function saveProgress(){
    if(!m?.chapter)return Promise.resolve(false);
    const token=generation,c=m.chapter,p=profile;
    for(const q of [...c.sections.flatMap(s=>s.questions),...c.questions]){const value=m.drafts['answer:'+q.id];if(value!==undefined){const old=m.answers[q.id];if(value!==(typeof old==='string'?old:old?.answer||''))m.answers[q.id]={answer:value,feedback:'',language:m.support};}}
    const notes=m.notes,answerDrafts=JSON.stringify(Object.entries(m.drafts).filter(([k])=>k.startsWith('answer:')));
    const payload={book_id:m.bookId,chapter:c.number,section_id:section()?.id,completed_sections:[...m.completedSections],completed:m.completed,answers:JSON.parse(JSON.stringify(m.answers)),notes};
    saveQueue=saveQueue.catch(()=>{}).then(async()=>{try{await request('/api/story/progress',payload,p);if(live(token)&&m.chapter===c){m.saveError=false;c.progress.notes=notes;if(m.notes===notes&&answerDrafts===JSON.stringify(Object.entries(m.drafts).filter(([k])=>k.startsWith('answer:'))))m.savedMessage=tr('savedNotes');const status=root.querySelector('[data-notes-status]');if(status)status.textContent=m.savedMessage;if(c.mode==='paper')draw();}return true;}catch(error){if(live(token)&&m.chapter===c){m.saveError=true;m.error=error.message;draw();}return false;}});
    return saveQueue;
  }
  async function loadChapter(n,position='saved'){
    const token=generation,ticket=++chapterTicket;stopAudio();audioPlayer.stop();cancelRecording();
    clearSelection();m.atEnd=false;m.exercise=null;m.expanded.clear();m.guide=null;m.lastTeacherContext=null;m.dockOpen=false;m.selected=Number(n);m.chapter=null;m.navigating=false;m.chapterLoading=true;m.chapterError='';m.error='';m.results={};m.busy=new Set();lastChapter.set(bookKey(),Number(n));remember('chapter.'+bookKey(),Number(n));draw();
    try{
      const c=await request(`/api/story/chapter?book_id=${encodeURIComponent(m.bookId)}&number=${Number(n)}`);
      if(!live(token)||ticket!==chapterTicket)return;
      m.chapter=c;m.answers=c.progress.answers||{};m.completedSections=c.progress.completed_sections||[];m.completed=!!c.progress.completed;
      m.drafts=drafts.get(key(c.number))||{};drafts.set(key(c.number),m.drafts);m.notes=m.drafts.notes??c.progress.notes??'';m.savedMessage=m.notes===(c.progress.notes||'')?'':tr('unsavedNotes');m.active=position==='first'?0:position==='last'?Math.max(0,c.sections.length-1):Math.max(0,c.sections.findIndex(s=>s.id===c.progress.section_id));m.chapterLoading=false;m.saveError=false;draw();
    }catch(error){if(live(token)&&ticket===chapterTicket){m.chapterLoading=false;m.chapterError=error.message;draw();}}
  }
  async function loadLibrary(){
    const token=generation;clearTimeout(offlineTimer);m.loading=true;m.error='';draw();
    try{
      const r=await request('/api/story');
      if(!live(token))return;
      m.books=r.books;
      const choice=lastBook.get(profile)||stored('book.'+profile,DEFAULT_BOOK);
      let id=choice;
      if(choice===PAPER_CHOICE)id=GUIDE;
      else if(choice===GUIDE||choice===DIGITAL_GUIDE)id=hasDigitalGuide()?DIGITAL_GUIDE:GUIDE;
      m.book=m.books.find(b=>b.id===id)||m.books.find(b=>b.id===DEFAULT_BOOK);
      m.bookId=m.book.id;
      m.importDraft=importDraftFor(bookKey());
      m.continuous=stored('continuous.'+bookKey(),'0')==='1';
      const pace=Number(stored('pace.'+bookKey(),'1'));
      m.pace=narratedBook()&&readingRates.includes(pace)?pace:1;
      if(narratedBook()){
        const voice=stored('voice.'+bookKey(),'auto');
        if(voice==='teacher'||Object.hasOwn(narratorNames,voice)&&narratorNames[voice])m.voice=voice;
      }
      m.offline=null;m.loading=false;
      // Checking hundreds of cached recordings must not delay the first page.
      void refreshOffline(token);
      const previous=lastChapter.get(bookKey())||Number(stored('chapter.'+bookKey(),0));
      const c=m.book.chapters.find(c=>c.number===previous)||m.book.chapters.find(c=>!c.completed)||m.book.chapters[0];
      if(c)await loadChapter(c.number);else{m.chapter=null;m.selected=null;m.chapterLoading=false;draw();}
    }catch(error){if(live(token)){m.loading=false;m.error=error.message;draw();}}
  }
  async function saveBeforeLeaving(){
    const token=generation,c=m.chapter;
    if(!c||!section())return true;
    const dirty=m.notes!==(c.progress.notes||'')||Object.keys(m.drafts).some(k=>k.startsWith('answer:'));
    return (!dirty||await saveProgress())&&live(token)&&m.chapter===c;
  }
  async function selectBook(id){
    if(m.navigating||!m.books.some(b=>b.id===id))return;
    if(id!==m.bookId){
      cancelLiveTurn();
      if(!await saveBeforeLeaving())return;
      const choice=id===GUIDE&&hasDigitalGuide()?PAPER_CHOICE:id;
      lastBook.set(profile,choice);remember('book.'+profile,choice);await render();
    }
    // The shelf can fill the whole phone screen, even for an open book.
    if(m?.bookId===id&&m.chapter&&m.chapter.mode!=='paper')scrollToPage('instant');
  }
  async function help(action,options={}){
    const c=m?.chapter,s=section();if(!c||!s||m.navigating)return;
    const token=generation,k=options.key||`${action}:${s.id}`,language=options.language||m.support;
    const context=action==='explain'&&!options.selectedText&&!options.questionId&&(options.text||options.audio)?options.teacherContext||teacherContext():null;
    if(busy(k))return;
    pauseNarration();stopTeacher();const replyTicket=teacherTicket,teacher=state.data.settings.teacher,guide=m.guide;
    const payload={book_id:m.bookId,chapter:c.number,section_id:s.id,action,language,...(options.questionId?{question_id:options.questionId}:{}),...(options.text!==undefined?{text:options.text}:{}),...(options.selectedText?{selected_text:options.selectedText}:{}),...(options.transcript?{transcript:options.transcript}:{}),...(options.audio?{audio:options.audio}:{}),...(context?{teacher_context:context}:{})};
    // Save the answer before model evaluation so a timeout cannot lose it.
    if(action==='answer'&&!options.audio){
      m.drafts['answer:'+options.questionId]=options.text;
      m.answers[options.questionId]={answer:options.text,feedback:'',language};
      await saveProgress();if(!live(token)||m.chapter!==c)return;
    }
    const quote=options.selectionKey?m.selection:null;
    if(quote)quote.error='';
    m.busy.add(k);m.error='';draw();
    try{const r=await request('/api/story/help',payload);if(!live(token)||m.chapter!==c)return;if(options.selectionKey)captureSelection();
      if(options.parent&&m.results[options.parent]?.heard!==options.transcript)return;
      delete m.results['transcript:'+k];
      if(action==='translate'){r.language=language;r.speech_segments=[{text:r.text,language}];r.translation=true;}
      if(quote&&options.audio&&r.heard&&(!m.drafts[k]||m.drafts[k]===m.results[k]?.heard)){
        // Allow a quick correction and resend without replacing a typed draft.
        m.drafts[k]=r.heard;
      }
      if(quote&&options.text&&m.drafts[k]?.trim()===options.text)delete m.drafts[k];
      m.results[k]={...r,explanation:action==='explain'&&r.language==='fr'&&r.feedback_kind!=='unclear',
        ...(options.selectedText?{selected_text:options.selectedText,question:options.text||''}:{})};
      if(quote&&options.selectedText&&action==='translate'){
        quote.translations||={};
        quote.translations[language]=m.results[k];
      }
      if(c.mode==='paper'||narratedBook()){
        const when=new Date().toISOString(),question=options.text||options.transcript||r.heard||'';
        const content=[options.selectedText,question].filter(Boolean).join('\n\n')||action;
        c.history||=[];
        c.history.push({role:'user',content,created:when},{role:'assistant',content:r.text,created:when});
      }
      const sameSection=section()?.id===s.id,current=replyTicket===teacherTicket&&teacher===state.data.settings.teacher&&sameSection&&(!quote||m.selection===quote&&quote.key===options.selectionKey);
      if(sameSection&&guide&&m.guide===guide){
        if(action==='answer'&&r.feedback_kind!=='unclear'&&(options.text||r.heard||'').trim()&&guide.qid===options.questionId)m.guide={...guide,stage:'feedback'};
        if(action==='read'&&r.feedback_kind!=='unclear'&&guide.scope!=='chapter')askGuideQuestion('section',false);
      }
      const liveReply=options.liveReply&&m.liveMode&&options.liveReply===m.liveReply;
      if(current&&liveReply)Object.assign(m.liveReply,{text:r.text,language:r.language||language,explanationKey:k});
      else if(m.liveReply?.explanationKey===k)m.liveReply=null;
      const q=action==='read'&&r.feedback_kind!=='unclear'&&m.guide?.stage==='question'?guideQuestion():null;
      const automatic=state.data.settings.auto_speak&&(action!=='translate'||state.data.settings.auto_translate);
      if(current&&(options.liveReply?liveReply:automatic||m.liveMode&&q)){
        const prompt=q?{qid:q.id}:liveReply?{qid:options.followUp}:null;
        const segments=resultSpeechSegments(r);
        if(segments){
          const parts=[...segments];
          if(q&&!parts.map(part=>part.text).join('').includes(q.prompt))parts.push({text:q.prompt,language:'it'});
          speakParts(parts,k,prompt);
        }else{
          // Older flat replies need the separately voiced Italian follow-up.
          const appended=q&&r.text.trimEnd().endsWith(q.prompt);
          const spoken=appended?r.text.trimEnd().slice(0,-q.prompt.length).trimEnd():r.text;
          speakParts([{text:spoken,language:r.language||language},...(q&&(appended||!r.text.includes(q.prompt))?[{text:q.prompt,language:'it'}]:[])],k,prompt);
        }
      }
      if(action==='answer'){m.answers[options.questionId]={answer:options.text||r.heard||'',feedback:r.text,language:r.language,...(resultSpeechSegments(r)?{speech_segments:r.speech_segments}:{})};m.drafts['answer:'+options.questionId]=options.text||r.heard||'';void saveProgress();}
    }catch(error){
      if(live(token)&&m.chapter===c){
        if(quote){
          delete m.results[k];
          if(m.selection===quote&&(options.parent||k)===selectionKey(quote.view))quote.error=errorText(error);
        }else if(options.liveReply&&m.liveReply===options.liveReply)m.liveReply.text=errorText(error);
        else m.error=errorText(error);
      }
    }finally{
      if(live(token)&&m.chapter===c){
        m.busy.delete(k);draw();
        if(options.liveReply&&options.liveReply===m.liveReply)
          revealPhrase(root.querySelector('.story-word.is-discussed')?.getBoundingClientRect());
        if(quote&&quote===m.selection){
          const popup=root.querySelector('.story-selection');
          const result=popup?.querySelector('.story-selection-error,.story-selection-result');
          if(result&&document.activeElement?.id!=='story-selection-question'&&result.offsetTop+result.offsetHeight>popup.clientHeight)
            popup.scrollTop=result.offsetTop-48;
        }
      }
    }
  }
  function move(delta,guided=false,scroll=true){const next=m.active+delta;if(next<0||next>=m.chapter.sections.length)return;stopAudio();audioPlayer.stop();cancelRecording();clearSelection();m.atEnd=false;m.exercise=null;m.expanded.clear();m.lastTeacherContext=null;m.dockOpen=false;m.active=next;if(!guided)m.guide=null;m.error='';draw();void saveProgress();if(scroll)root.querySelector('.story-reader')?.scrollIntoView({block:'start',behavior:'smooth'});}
  async function importText(){
    const d=m.importDraft,token=generation;if(!d.text.trim())throw Error(tr('noText'));
    const source=Object.fromEntries(Object.entries({title:d.title,url:d.url,rights:d.rights}).filter(([,v])=>v.trim()));
    let payload={book_id:m.bookId,language:'it',source,replace:d.replace};
    if(d.format==='json'){const parsed=JSON.parse(d.text);if(!parsed||typeof parsed!=='object'||Array.isArray(parsed))throw Error(tr('error'));if(Object.hasOwn(parsed,'book_id')&&parsed.book_id!==m.bookId)throw Error(tr('wrongBook'));payload={...payload,...(Object.hasOwn(parsed,'language')?{language:parsed.language}:{}),source:{...(parsed.source||{}),...source},...(parsed.chapters?{chapters:parsed.chapters}:{text:parsed.text}),...(Object.hasOwn(parsed,'questions')?{questions:parsed.questions}:{})};}
    else if(d.target==='book')payload.text=d.text;else payload.chapters=[{number:Number(d.number),text:d.text}];
    m.busy.add('import');draw();try{await request('/api/story/import',payload);if(!live(token))return;m.importOpen=false;d.text='';await loadLibrary();}finally{if(live(token)){m.busy.delete('import');draw();}}
  }
  async function saveNotes(){const token=generation,c=m.chapter;m.busy.add('notes');draw();try{return await saveProgress();}finally{if(live(token)&&m.chapter===c){m.busy.delete('notes');draw();}}}
  function closeNotebook(){if(printDialog){document.title=printDialog.dataset.previousTitle||document.title;printDialog.close();printDialog.remove();printDialog=null;}}
  function notebookChapter(c){
    const lesson=c.paper_lesson,answers=c.progress.answers||{};
    const questions=[...c.sections.flatMap(s=>s.questions),...c.questions,...(c.previous_questions||[])];
    return `<article class="story-notebook-chapter"><p class="story-eyebrow">${e(tr('chapter'))} ${c.number}${lesson?' · B1+ / B2':''}</p><h2>${e(c.title)}</h2>${lesson?`<h3>${e(tr('beforeReading'))}</h3><p>${e(lessonText(lesson.pre_read))}</p><h3>${e(tr('afterReading'))}</h3><p>${e(lessonText(lesson.context))}</p><p>${e(lessonText(lesson.support?.[m.support]))}</p><h3>${e(tr('languageFocus'))}</h3><p>${e(lessonText(lesson.language_focus))}</p>`:''}${questions.map(q=>{const a=answers[q.id],answer=typeof a==='string'?a:a?.answer||'';return `<section class="story-notebook-question"><h3>${e(q.prompt)}</h3><p class="${answer?'':'story-notebook-blank'}">${e(answer)||' '}</p>${a?.feedback?`<small>${e(tr('teacher'))}</small><p>${emphasis(a.feedback)}</p>`:''}</section>`;}).join('')}<h3>${e(tr('notes'))}</h3><p class="${c.progress.notes?'':'story-notebook-blank'}">${e(c.progress.notes)||' '}</p>${c.history?.length?`<h3>${e(tr('history'))}</h3>${c.history.map(item=>`<section class="story-notebook-exchange"><small>${e(tr(item.role==='assistant'?'teacher':'learner'))}</small><p>${e(item.content)}</p></section>`).join('')}`:''}${lesson?.sources?.length?`<small>${e(tr('lessonSources'))}: ${lesson.sources.map(item=>{const link=url(typeof item==='string'?item:item.url);return link?`<a href="${e(link)}">${e(link)}</a>`:'';}).filter(Boolean).join(' · ')}</small>`:''}</article>`;
  }
  async function openNotebook(all){
    const token=generation,c=m.chapter,p=profile,book=m.bookId;pauseNarration();stopTeacher();cancelRecording();m.busy.add('notebook');draw();
    try{
      if(!await saveProgress()||!live(token)||m.chapter!==c)return;
      const notebook=await request(`/api/story/notebook?book_id=${encodeURIComponent(book)}${all?'':'&chapter='+c.number}`,undefined,p);
      if(!live(token)||m.chapter!==c)return;
      closeNotebook();const dialog=document.createElement('dialog');printDialog=dialog;dialog.className='story-print-dialog';dialog.dataset.previousTitle=document.title;document.title=notebook.title+' · '+tr('notebook');dialog.setAttribute('aria-label',tr('notebook'));
      const learner=state.data.profile?.name||document.querySelector('.profile-name')?.textContent||p;
      dialog.innerHTML=`<div class="story-print-toolbar"><div><strong>${e(tr('notebook'))}</strong><p>${e(tr('printHint'))}</p></div><button type="button" data-notebook-print>${e(tr('print'))}</button><button type="button" data-notebook-close>${e(tr('close'))}</button></div><header class="story-notebook-heading"><h1>${e(notebook.title)}</h1><p>${e(notebook.author)} · ${e(learner)} · ${e(new Date().toLocaleDateString(state.data.settings.base==='en'?'en-GB':'fr-FR'))}</p><p>${e(tr('notebookNote'))} ${e(tr('editionNote'))}</p></header>${notebook.chapters.map(notebookChapter).join('')}`;
      dialog.querySelector('[data-notebook-print]').addEventListener('click',()=>{if(live(token)&&m.chapter===c)window.print();});dialog.querySelector('[data-notebook-close]').addEventListener('click',closeNotebook);dialog.addEventListener('cancel',event=>{event.preventDefault();closeNotebook();});document.body.append(dialog);dialog.showModal();
    }finally{if(live(token)&&m.chapter===c){m.busy.delete('notebook');draw();}}
  }
  function base64(buffer){const bytes=new Uint8Array(buffer);let binary='';for(let i=0;i<bytes.length;i+=8192)binary+=String.fromCharCode(...bytes.subarray(i,i+8192));return btoa(binary);}
  async function uploadAudio(){
    const c=m.chapter,s=section(),files=m.audioFiles[s.id],token=generation,k='upload:'+s.id;
    if(!files?.audio||files.audio.size>15*1024*1024)throw Error(tr('noAudio'));
    m.busy.add(k);draw();try{let timing;if(files.timing){if(files.timing.size>1024*1024)throw Error('Timing file too large');const v=JSON.parse(await files.timing.text());timing=Array.isArray(v)?v:v.words;}
      const audio=base64(await files.audio.arrayBuffer());if(!live(token)||m.chapter!==c)return;
      await request('/api/story/audio',{book_id:m.bookId,chapter:c.number,section_id:s.id,filename:files.audio.name,audio,...(timing?{timings:timing}:{})});
      if(live(token)&&m.chapter===c){
        if(section().id===s.id)stopAudio();
        c.recordings||=[];
        if(!c.recordings.includes(s.id))c.recordings.push(s.id);
        delete m.audioFiles[s.id];toast(tr('audioAdded'));
      }
    }finally{if(live(token)&&m.chapter===c){m.busy.delete(k);draw();}}
  }
  // Only a completed teacher prompt may arm the mic. Leaving the page or
  // interrupting the turn also invalidates a transcription already in flight.
  function cancelLiveTurn(){
    if(!m)return;
    m.livePrompt=null;m.liveRequest=null;
    if(recorder?.action==='live')cancelRecording();
  }
  function hideLiveTurn(){
    if(!document.hidden||!m?.liveMode)return;
    cancelLiveTurn();m.liveReply=null;draw();
  }
  function quoteStart(quote){
    if(typeof quote!=='string'||!quote||quote.length>1500)return -1;
    const text=section().text,word=/[\p{L}\p{N}_]/u;
    // A spoken "casa" must not mark the first four letters of "casale".
    for(let i=text.indexOf(quote);i>=0;i=text.indexOf(quote,i+1)){
      if(!word.test(text.charAt(i-1))&&!word.test(text.charAt(i+quote.length)))return i;
    }
    return -1;
  }
  async function handleLiveTurn(r,audio){
    m.liveRequest=r;draw();
    const data={book_id:m.bookId,chapter:r.chapter.number,section_id:r.sid,audio};
    if(r.qid)data.question_id=r.qid;
    let response;
    try{response=await request('/api/story/live',data);}
    catch(error){
      if(m?.liveRequest===r){m.liveRequest=null;m.liveReply={text:errorText(error)};draw();}
      return;
    }
    if(!live(r.token)||m.liveRequest!==r||!m.liveMode||document.hidden||m.chapter!==r.chapter||section()?.id!==r.sid)return;
    m.liveRequest=null;
    const {action,text,selected_text:quote,language}=response||{};
    if(typeof text!=='string'||!text.trim()||text.length>2500){
      m.liveReply={text:tr('liveIdle')};draw();return;
    }
    const reply=m.liveReply={heard:text};
    // Nothing from the teacher's free-form reply is ever dispatched as an action.
    // The local recognizer can only ask for these reader operations.
    switch(action){
      case 'stop':m.liveReply=null;break;
      case 'continue':
        if(!m.atEnd&&!m.exercise&&!player?.ended)return play();
        return turnByVoice(1);
      case 'previous':return turnByVoice(-1);
      case 'next':return turnByVoice(1);
      case 'repeat':return play(true);
      case 'next_question':{
        const scope=m.exercise?.scope||'section',items=exerciseItems(scope);
        const next=items[items.findIndex(q=>q.id===m.exercise?.qid)+1];
        if(next)return openExercise(scope,next.id,true);
        reply.text=tr('lastQuestion');break;
      }
      case 'questions':{
        const scope=response.scope==='chapter'||!section().questions.length?'chapter':'section';
        const next=exerciseItems(scope).find(q=>!answered(q));
        if(exerciseItems(scope).length)return openExercise(scope,next?.id,true);
        break;
      }
      case 'answer':
        if(!r.qid||m.exercise?.qid!==r.qid)break;
        return help('answer',{questionId:r.qid,key:'answer:'+r.qid,text,liveReply:reply});
      case 'explain':
      case 'translate':{
        if(quote){
          const start=quoteStart(quote);
          if(start<0)break;
          reply.start=start;reply.end=start+quote.length;
        }
        return help(action,{key:'ask:'+r.sid,liveReply:reply,followUp:r.qid,
          questionId:action==='translate'&&response.scope==='question'?r.qid:null,
          text:action==='explain'?text:undefined,selectedText:quote,teacherContext:r.teacherContext,language});
      }
      default:reply.text=tr('liveIdle');
    }
    draw();
  }
  function turnByVoice(delta){
    const destination=pageDestination(delta);
    if(!destination.disabled)return navigatePage(delta,true);
    m.liveReply.text=destination.reason||tr(delta>0?'lastPage':'firstPage');draw();
  }
  function dispose(rec){clearTimeout(rec.timer);if(rec.node?.port)rec.node.port.onmessage=null;try{rec.node?.disconnect();rec.source?.disconnect();rec.gain?.disconnect();}catch{}rec.stream?.getTracks().forEach(t=>t.stop());if(rec.context&&rec.context.state!=='closed')void rec.context.close().catch(()=>{});}
  function cancelRecording(){const r=recorder;recorder=null;if(r){dispose(r);r.frames=[];}if(m)m.recording='';}
  async function finishRecording(){
    const r=recorder;if(!r||!r.rate)return;recorder=null;dispose(r);
    if(!live(r.token)||m.chapter!==r.chapter||section()?.id!==r.sid)return;
    m.recording='';
    if(r.voiced<.2){
      if(r.action==='live'){if(!m.liveReply)m.liveReply={text:tr('liveIdle')};}
      else (r.selection||m).error=tr('noSpeech');
      draw();return;
    }
    const samples=new Float32Array(r.samples);let offset=0;for(const f of r.frames){samples.set(f,offset);offset+=f.length;}r.frames=[];
    if(r.action==='live')return handleLiveTurn(r,encodeWav(samples,r.rate));
    await help(r.action,{audio:encodeWav(samples,r.rate),
      ...(r.selection?{selectionKey:r.selection.key,selectedText:r.selection.text}:{teacherContext:r.teacherContext}),...(r.qid?{questionId:r.qid}:{}),key:r.key||(r.action==='answer'?'answer:'+r.qid:r.action+':'+r.sid)});
  }
  async function record(action='read',qid=null,resultKey=null,selection=null){
    if(recorder)return finishRecording();
    const context=(action==='live'||action==='explain'&&!selection)?teacherContext():null;pauseNarration();stopTeacher();
    if(selection)selection.error='';
    if(!navigator.mediaDevices?.getUserMedia){if(action==='live'){m.liveMode=false;toast(tr('mic'));}(selection||m).error=tr('mic');draw();return;}
    const r={token:generation,chapter:m.chapter,sid:section().id,action,qid,selection,key:resultKey,teacherContext:context,frames:[],samples:0,voiced:0,lastVoice:0,noise:.002};recorder=r;m.recording='starting';draw();
    const valid=()=>recorder===r&&live(r.token)&&m.chapter===r.chapter&&section()?.id===r.sid;
    if(action==='live'){
      // Some mobile browsers leave a permission request or AudioContext suspended.
      r.timer=setTimeout(()=>{if(valid()){cancelLiveTurn();m.liveReply={text:tr('liveIdle')};draw();}},15000);
    }
    try{r.stream=await navigator.mediaDevices.getUserMedia({audio:{echoCancellation:true,noiseSuppression:true,autoGainControl:true,...(state.data.settings.mic_device?{deviceId:{ideal:state.data.settings.mic_device}}:{})}});if(!valid()){dispose(r);return;}
      r.context=new AudioContext();r.rate=r.context.sampleRate;await r.context.audioWorklet.addModule('/capture.js');await r.context.resume();if(!valid()){dispose(r);return;}
      r.source=r.context.createMediaStreamSource(r.stream);r.node=new AudioWorkletNode(r.context,'pcm-recorder');r.gain=r.context.createGain();r.gain.gain.value=0;r.source.connect(r.node);r.node.connect(r.gain);r.gain.connect(r.context.destination);
      r.node.port.onmessage=event=>{if(!valid())return;const f=event.data,remaining=Math.max(0,Math.floor(r.rate*29)-r.samples);if(!remaining){void finishRecording();return;}const part=f.slice(0,remaining);r.frames.push(part);r.samples+=part.length;let power=0;for(const x of part)power+=x*x;const rms=Math.sqrt(power/part.length);
        if(rms>Math.max(.007,r.noise*3)){r.voiced+=part.length/r.rate;r.lastVoice=r.samples;}else if(!r.voiced)r.noise=r.noise*.98+Math.min(rms,.015)*.02;
        const pause=Math.max(action==='live'?0.75:1.2,state.data.settings.pause_ms/1000);
        const quiet=action==='live'&&r.voiced<.2&&r.samples/r.rate>=8;
        if(quiet||r.voiced>=.2&&(r.samples-r.lastVoice)/r.rate>pause)void finishRecording();};
      clearTimeout(r.timer);r.timer=setTimeout(()=>void finishRecording(),29000);m.recording='recording';draw();
    }catch(error){
      const report=valid();if(recorder===r)recorder=null;dispose(r);
      if(report){
        m.recording='';(selection||m).error=error.name==='NotAllowedError'?tr('mic'):error.message;
        if(action==='live'){m.liveMode=false;toast(m.error);}
        draw();
      }
    }
  }
  async function click(event){
    const b=event.target.closest('[data-story]');if(!b||b.disabled)return;const action=b.dataset.story.replace('selection-toolbar-','selection-');
    if(action==='dub'){pauseNarration();stopTeacher();cancelRecording();m.guide=null;return;}
    if(m.navigating&&navigationAudioActions.includes(action))return;
    if(action.startsWith('selection-')&&!m.selection)return;
    if(action==='selection-listen')return speakResult({text:m.selection.text,language:'it'},selectionKey('listen'));
    if(m.selection&&(action==='selection-record'||action==='floating-record'||action==='selection-ask'||action==='floating-ask')){
      const selected=m.selection;
      if(recorder)return action.endsWith('record')?finishRecording():undefined;
      const voice=action.endsWith('record');
      if(voice&&busy(selectionKey('ask')))return;
      selected.view='ask';selected.error='';
      if(voice)return record('explain',null,selectionKey('ask'),selected);
      pauseNarration();stopTeacher();refreshSelectionPanel();
      root.querySelector('#story-selection-question')?.focus({preventScroll:true});positionSelectionToolbar();return;
    }
    if(action==='end-continue')return navigatePage(1,true);
    if(action==='end-questions'||action==='end-chapter'){
      const scope=action==='end-chapter'?'chapter':'section';
      const next=exerciseItems(scope).find(q=>!answered(q));
      return openExercise(scope,next?.id,state.data.settings.auto_speak);
    }
    if(action==='page-previous'||action==='page-next')return navigatePage(action==='page-previous'?-1:1);
    if(action==='floating-toggle')return toggleFloating();
    if(action==='floating-ask')return openFloatingQuestion(true);
    if(action==='floating-record'){
      if(m.liveMode&&!m.dockOpen)return record('live',m.exercise?.qid);
      m.dockOpen=true;return record('explain',null,'ask:'+section().id);
    }
    if(action==='floating-cancel'){cancelLiveTurn();cancelRecording();draw();return;}
    if(action==='floating-book')return play();
    if(action==='floating-simplify')return help('explain',{key:'ask:'+section().id,language:'fr',text:'Peux-tu reformuler ce que tu viens de dire en français plus simple, avec un petit exemple ?'});
    if(action==='selection-read')return readSelection();
    if(action==='selection-clear'){clearSelection();refreshSelectionPanel();return;}
    if(action==='selection-translate')return selectedHelp('translate',undefined,b.dataset.language);
    if(action==='selection-explain')return selectedHelp('explain');
    if(action==='questions-toggle')return toggleExercises(b.dataset.scope);
    if(action==='question-select'||action==='question-next')return openExercise(b.dataset.scope,b.dataset.question,!!m.guide&&state.data.settings.auto_speak);
    if(action==='guide-start')return startGuide();
    if(action==='guide-stop'){m.guide=null;pauseNarration();stopTeacher();cancelRecording();draw();return;}
    if(action==='guide-replay')return speakGuide();
    if(action==='guide-question')return askGuideQuestion();
    if(action==='guide-next')return nextGuide();
    if(action==='guide-write')return focusQuestion();
    if(action==='guide-answer'){const q=guideQuestion();if(q)return record('answer',q.id);return;}
    if(action==='lesson-play')return speakLessonPart(b.dataset.lessonPart);
    if(action==='shelf-scroll'){
      const shelf=root.querySelector('.story-shelf');
      shelf.scrollBy({left:+b.dataset.step*shelf.clientWidth*.85,behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'instant':'smooth'});
      return;
    }
    if(action==='book')return selectBook(b.dataset.book);
    if(action==='chapter'){
      cancelLiveTurn();
      if(!await saveBeforeLeaving())return;
      return loadChapter(Number(b.dataset.number));
    }
    if(action==='notebook-chapter'||action==='notebook-book')return openNotebook(action==='notebook-book');
    if(action==='complete-paper'&&m.chapter.mode==='paper'){m.completedSections=m.chapter.sections.map(s=>s.id);m.completed=true;m.book.chapters.find(c=>c.number===m.chapter.number).completed=true;draw();return saveProgress();}
    if(action==='retry')return loadLibrary();if(action==='retry-chapter')return loadChapter(m.selected);
    if(action==='import-toggle'){m.importOpen=!m.importOpen;draw();return;}
    if(action==='repeat')return play(true);
    if(action==='record')return record();if(action==='answer-record')return record('answer',b.dataset.question);if(action==='discuss-record')return record('discuss');
    if(action==='translate'||action==='explain')return help(action,{language:b.dataset.language});
    if(action==='transcript-play'){
      const k=b.dataset.parent,r=m.results[k];
      if(r?.heard)speakResult({text:r.heard,language:r.heard_language||'it'},'heard:'+k);
      return;
    }
    if(action==='transcript-translate'){
      const parent=b.dataset.parent,transcript=m.results[parent]?.heard;
      if(transcript)return help('translate',{key:'transcript:'+parent,transcript,language:b.dataset.language,parent,selectionKey:b.closest('.story-selection')?m.selection?.key:null});
      return;
    }
    if(action==='question-translation'||action==='question-play'){const q=exerciseItems(b.dataset.scope).find(q=>q.id===b.dataset.question);if(!q)return;if(action==='question-play')return speakQuestion(q);return help('translate',{key:'question:'+q.id,questionId:q.id,language:b.dataset.language});}
    if(action==='explanation-translate')return toggleExplanation(b.dataset.result);
    if(action==='feedback-play'){let r=m.results[b.dataset.result];if(!r&&b.dataset.result.startsWith('answer:')){const a=m.answers[b.dataset.result.slice(7)];r=savedFeedback(a);}speakResult(displayedReply(r),b.dataset.result);return;}
    if(action==='complete-section'){if(!m.completedSections.includes(section().id))m.completedSections.push(section().id);draw();return saveProgress();}
    if(action==='complete-chapter'&&m.chapter.sections.every(s=>m.completedSections.includes(s.id))){m.completed=true;m.book.chapters.find(c=>c.number===m.chapter.number).completed=true;draw();return saveProgress();}
    if(action==='save')return saveProgress();
  }
  async function submit(event){
    const f=event.target.closest('[data-story-form]');if(!f)return;
    if(f.dataset.storyForm==='floating-ask'){const k='ask:'+section().id,text=(m.drafts['floating-'+k]||'').trim();if(!text)throw Error(tr('noAnswer'));return help('explain',{text,key:k});}
    if(f.dataset.storyForm==='selection'){
      const text=f.querySelector('textarea').value.trim();
      if(!text){m.selection.error=tr('noAnswer');draw();return;}
      return selectedHelp('ask',text);
    }
    if(f.dataset.storyForm==='notes')return saveNotes();
    if(f.dataset.storyForm==='import')return importText();if(f.dataset.storyForm==='audio-import')return uploadAudio();
    if(f.dataset.storyForm==='answer'){const id=f.dataset.question,saved=m.answers[id],text=(m.drafts['answer:'+id]??(typeof saved==='string'?saved:saved?.answer)??'').trim();if(!text)throw Error(tr('noAnswer'));return help('answer',{questionId:id,text,key:'answer:'+id});}
    if(f.dataset.storyForm==='discuss'){const k='discuss:'+section().id,text=(m.drafts[k]||'').trim();if(!text)throw Error(tr('noAnswer'));return help('discuss',{text,key:k});}
  }
  function input(event){const x=event.target;if(x.dataset.draft){m.drafts[x.dataset.draft]=x.value;if(x.dataset.draft==='notes')m.notes=x.value;if((m.chapter?.mode==='paper'||narratedBook())&&(x.dataset.draft==='notes'||x.dataset.draft.startsWith('answer:'))){m.savedMessage=tr('unsavedNotes');const status=root.querySelector('[data-notes-status]');if(status)status.textContent=m.savedMessage;}return;}const d=m.importDraft;const fields={'import-text':'text','source-title':'title','source-url':'url','source-rights':'rights','import-number':'number'};if(fields[x.dataset.field]){d[fields[x.dataset.field]]=x.value;if(x.dataset.field==='import-text')d.format='text';}}
  async function change(event){
    const x=event.target,f=x.dataset.field;
    if(f==='transcript-language'){
      const r=m.results[x.dataset.parent];if(r)r.heard_language=x.value;
      if(activeSpeechKey==='heard:'+x.dataset.parent)stopTeacher();
      return;
    }
    if(f==='support'){stopTeacher();if(player&&!player.paused)narrationTicket=teacherTicket;m.support=x.value;draw();}
    if(f==='pace'&&readingRates.includes(+x.value)){
      m.pace=+x.value;remember('pace.'+bookKey(),x.value);
      if(player)player.playbackRate=m.baseRate*m.pace;
      return;
    }
    if(f==='auto-continue'){
      m.continuous=x.checked;remember('continuous.'+bookKey(),x.checked?'1':'0');
      if(m.continuous&&m.atEnd){
        stopTeacher();draw();
        if(!m.selection&&!m.dockOpen&&!m.busy.size&&!recorder&&!pageDestination(1).disabled)return navigatePage(1,true);
      }else draw();
      return;
    }
    if(f==='live'){
      m.liveMode=x.checked;
      if(!m.liveMode){cancelLiveTurn();m.liveReply=null;}
      draw();
      return;
    }
    if(f==='voice'||f==='slow'||f==='characters'){
      const switching=f!=='slow'&&narratedBook();
      const resume=switching&&(m.speechLoading||player&&!player.paused),atEnd=m.atEnd;
      // Voices have different timelines. During a pause between speakers,
      // pick up at the next spoken word instead of replaying the page.
      const word=player&&!player.ended?timings.find(w=>w.end>player.currentTime)?.index:m.seekWord??m.resumeWord;
      const untimed=player&&!player.ended?m.narration==='imported'&&!timings.length:m.resumeUntimed;
      stopAudio();stopTeacher();
      if(f==='slow')m.slow=x.checked;
      else if(f==='characters'){
        if(x.checked)remember('singleVoice.'+bookKey(),m.voice);
        m.voice=x.checked?'cast':singleVoice();
      }else m.voice=x.value;
      if(switching){
        remember('voice.'+bookKey(),m.voice);
        m.atEnd=atEnd;
        m.resumeWord=word;m.resumeUntimed=untimed;
      }
      draw();
      if(resume)return play();
    }
    if(f==='import-target'){m.importDraft.target=x.value;draw();}if(f==='import-number')m.importDraft.number=Number(x.value);if(f==='replace')m.importDraft.replace=x.checked;
    if(f==='text-file'&&x.files[0]){const file=x.files[0],token=generation;if(file.size>1500000)throw Error('Text file exceeds 1.5 MB.');const text=await file.text();if(live(token)){m.importDraft.text=text;m.importDraft.format=file.name.endsWith('.json')?'json':'text';draw();}}
    if((f==='audio-file'||f==='timing-file')&&section()){m.audioFiles[section().id]||={};m.audioFiles[section().id][f==='audio-file'?'audio':'timing']=x.files[0];}
  }
  function guard(handler){return event=>{
    const token=generation;if(!live(token))return;
    const control=event.type==='click'&&event.target.closest('[data-story]')||
      event.type==='submit'&&event.target.closest('[data-story-form]');
    if(control){
      // Links pause local playback and still use the browser's native navigation.
      if(!control.matches('a[href]'))event.preventDefault();
      event.stopPropagation();
    }
    try{Promise.resolve(handler(event)).catch(error=>{if(live(token)){m.error=error.message||tr('error');draw();}});}catch(error){if(live(token)){m.error=error.message;draw();}}
  };}
  function stop(){document.removeEventListener('visibilitychange',hideLiveTurn);dockObserver?.disconnect();dockObserver=null;window.removeEventListener('teacher-audio-state',teacherAudioChanged);window.removeEventListener('resize',updateShelf);closeNotebook();clearSelection();cancelAnimationFrame(selectionFrame);document.removeEventListener('scroll',scheduleSelectionPosition,true);document.removeEventListener('pointerdown',selectionPointerDown,true);document.removeEventListener('pointermove',selectionPointerMove,true);document.removeEventListener('pointerup',selectionPointerUp,true);document.removeEventListener('pointercancel',selectionPointerCancel,true);window.removeEventListener('resize',scheduleSelectionPosition);window.visualViewport?.removeEventListener('resize',scheduleSelectionPosition);window.visualViewport?.removeEventListener('scroll',scheduleSelectionPosition);if(selectionListener)document.removeEventListener('selectionchange',selectionListener);document.removeEventListener('keydown',dismissOnEscape);root?.removeEventListener('toggle',rememberPanel,true);selectionListener=null;if(m)audioPlayer.stop();clearTimeout(offlineTimer);generation++;chapterTicket++;stopAudio();cancelRecording();if(root&&handlers)for(const [name,fn]of Object.entries(handlers))root.removeEventListener(name,fn);root=null;m=null;handlers=null;}
  function importDraftFor(draftKey){
    let importDraft=importDrafts.get(draftKey);
    if(!importDraft){importDraft={text:'',target:'book',number:1,title:'',url:'',rights:'',replace:false,format:'text'};importDrafts.set(draftKey,importDraft);}
    return importDraft;
  }
  async function render(){
    stop();root=document.getElementById('app');profile=state.profileId;
    m={selection:null,guide:null,atEnd:false,exercise:null,expanded:new Set(),continuous:false,liveMode:false,livePrompt:null,liveReply:null,liveRequest:null,navigating:false,dockOpen:false,lastTeacherContext:null,bookId:null,books:[],book:null,chapter:null,selected:null,loading:true,chapterLoading:false,active:0,answers:{},drafts:{},notes:'',savedMessage:'',completedSections:[],completed:false,results:{},busy:new Set(),error:'',saveError:false,support:state.data.settings.base,slow:false,voice:'auto',recording:'',speechLoading:false,seekWord:null,audioMessage:'',timing:'',audioFiles:{},importOpen:false,importDraft:null};
    window.addEventListener('teacher-audio-state',teacherAudioChanged);window.addEventListener('resize',updateShelf);selectionListener=selectionChanged;document.addEventListener('selectionchange',selectionListener);document.addEventListener('keydown',dismissOnEscape);root.addEventListener('toggle',rememberPanel,true);document.addEventListener('scroll',scheduleSelectionPosition,true);document.addEventListener('pointerdown',selectionPointerDown,true);document.addEventListener('pointermove',selectionPointerMove,true);document.addEventListener('pointerup',selectionPointerUp,true);document.addEventListener('pointercancel',selectionPointerCancel,true);window.addEventListener('resize',scheduleSelectionPosition);window.visualViewport?.addEventListener('resize',scheduleSelectionPosition);window.visualViewport?.addEventListener('scroll',scheduleSelectionPosition);
    document.addEventListener('visibilitychange',hideLiveTurn);
    handlers={click:guard(click),submit:guard(submit),input:guard(input),change:guard(change),pointerdown:guard(selectionPointer),focusin:guard(scheduleSelectionPosition),focusout:guard(scheduleSelectionPosition)};for(const[name,fn]of Object.entries(handlers))root.addEventListener(name,fn);await loadLibrary();
  }
  function pause(){pauseNarration();cancelRecording();if(m){m.guide=null;stopTeacher();draw();}}
  window.StoryTime={render,stop,pause};
})();
