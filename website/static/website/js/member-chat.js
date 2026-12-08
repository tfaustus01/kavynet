document.addEventListener('DOMContentLoaded', () => {
    const messageList = document.getElementById('member-chat-messages');
    const csrfToken = document.querySelector('[name=csrfmiddlewaretoken]')?.value;
    if (!messageList) return;

    let lastMessageCount = messageList.querySelectorAll('[data-message-id]').length;
    let typingTimer = null;
    const knownMessageIds = new Set(
        Array.from(messageList.querySelectorAll('[data-message-id]'), (article) => article.dataset.messageId)
    );
    const notificationButton = document.getElementById('member-chat-notifications');
    const notificationStatus = document.getElementById('member-chat-notification-status');
    let notificationsEnabled = 'Notification' in window && Notification.permission === 'granted';
    let notificationStatusTimer = null;

    const updateNotificationButton = () => {
        if (!notificationButton) return;
        const label = notificationsEnabled
            ? notificationButton.dataset.enabledLabel
            : notificationButton.dataset.enableLabel;
        notificationButton.setAttribute('aria-label', label);
        notificationButton.title = label;
        notificationButton.setAttribute('aria-pressed', String(notificationsEnabled));
    };

    const showNotificationStatus = (message) => {
        if (!notificationStatus) return;
        notificationStatus.textContent = message;
        notificationStatus.hidden = false;
        window.clearTimeout(notificationStatusTimer);
        notificationStatusTimer = window.setTimeout(() => {
            notificationStatus.hidden = true;
        }, 4000);
    };

    notificationButton?.addEventListener('click', async () => {
        if (!('Notification' in window)) {
            showNotificationStatus(notificationButton.dataset.unavailableMessage);
            return;
        }

        if (notificationsEnabled) {
            notificationsEnabled = false;
            updateNotificationButton();
            showNotificationStatus(notificationButton.dataset.disabledMessage);
            return;
        }

        if (Notification.permission === 'denied') {
            showNotificationStatus(notificationButton.dataset.deniedMessage);
            return;
        }

        if (Notification.permission !== 'granted') {
            try {
                await Notification.requestPermission();
            } catch {
                showNotificationStatus(notificationButton.dataset.unavailableMessage);
                return;
            }
        }

        notificationsEnabled = Notification.permission === 'granted';
        updateNotificationButton();
        showNotificationStatus(
            notificationsEnabled
                ? notificationButton.dataset.enabledMessage
                : notificationButton.dataset.deniedMessage
        );
    });
    updateNotificationButton();

    const notifyIncomingMessage = (message) => {
        const text = message.body || messageList.dataset.notificationFallback;
        showNotificationStatus(`${message.sender_name}: ${text}`);

        if (!notificationsEnabled || !document.hidden || Notification.permission !== 'granted') return;

        try {
            const notification = new Notification(messageList.dataset.notificationTitle, {
                body: text,
                tag: `member-chat-${message.id}`,
            });
            notification.addEventListener('click', () => {
                window.focus();
                notification.close();
            });
        } catch {
            showNotificationStatus(notificationButton.dataset.unavailableMessage);
        }
    };

    const postJson = async (url, body = {}) => {
        const form = new FormData();
        Object.entries(body).forEach(([key, value]) => form.append(key, value));
        const response = await fetch(url, {
            method: 'POST',
            headers: {
                'X-CSRFToken': csrfToken || '',
                'X-Requested-With': 'XMLHttpRequest',
            },
            body: form,
        });
        return response.ok ? response.json().catch(() => ({ ok: true })) : null;
    };

    const refreshMessages = async () => {
        if (!messageList.dataset.updatesUrl) return;
        try {
            const response = await fetch(messageList.dataset.updatesUrl, {
                headers: { 'X-Requested-With': 'XMLHttpRequest' },
            });
            if (!response.ok) return;

            const data = await response.json();
            const shouldScroll = messageList.scrollTop + messageList.clientHeight >= messageList.scrollHeight - 80;
            const incomingMessages = data.messages.filter(
                (message) => !message.is_mine && !knownMessageIds.has(String(message.id))
            );
            incomingMessages.forEach(notifyIncomingMessage);
            data.messages.forEach((message) => knownMessageIds.add(String(message.id)));
            if (data.messages.length === lastMessageCount && !incomingMessages.length) {
                updatePresence(data);
                return;
            }

            lastMessageCount = data.messages.length;
            messageList.replaceChildren();

            if (!data.messages.length) {
                const empty = document.createElement('p');
                empty.className = 'member-chat-welcome';
                empty.textContent = 'Start the conversation.';
                messageList.appendChild(empty);
            } else {
                data.messages.forEach((message) => {
                    const article = document.createElement('article');
                    article.className = `member-chat-message${message.is_mine ? ' is-mine' : ''}`;
                    article.dataset.messageId = message.id;

                    if (message.reply_to) {
                        const reply = document.createElement('div');
                        reply.className = 'member-chat-reply-preview';
                        reply.innerHTML = `<strong></strong><span></span>`;
                        reply.querySelector('strong').textContent = message.reply_to.sender_name;
                        reply.querySelector('span').textContent = message.reply_to.body;
                        article.appendChild(reply);
                    }

                    if (message.deleted) {
                        const deleted = document.createElement('p');
                        deleted.className = 'member-chat-deleted';
                        deleted.textContent = 'This message was deleted.';
                        article.appendChild(deleted);
                    } else {
                        if (message.body) {
                            const body = document.createElement('p');
                            body.textContent = message.body;
                            if (message.edited) {
                                const edited = document.createElement('small');
                                edited.className = 'member-chat-edited';
                                edited.textContent = ' Edited';
                                body.appendChild(edited);
                            }
                            article.appendChild(body);
                        }
                        if (message.voice_url) {
                            const audio = document.createElement('audio');
                            audio.className = 'member-chat-voice';
                            audio.controls = true;
                            audio.preload = 'metadata';
                            audio.src = message.voice_url;
                            article.appendChild(audio);
                        }
                        if (message.attachment_url) {
                            const attachment = document.createElement('a');
                            attachment.className = 'member-chat-attachment';
                            attachment.href = message.attachment_url;
                            attachment.target = '_blank';
                            attachment.rel = 'noopener';
                            attachment.textContent = message.attachment_name;
                            article.appendChild(attachment);
                        }

                        const actions = document.createElement('div');
                        actions.className = 'member-chat-actions';
                        actions.innerHTML = '<button type="button" data-reply-id=""></button><button type="button" data-reaction-id="" data-emoji="❤️">❤️</button>';
                        const replyButton = actions.querySelector('[data-reply-id]');
                        replyButton.dataset.replyId = message.id;
                        replyButton.dataset.replyBody = message.body;
                        replyButton.textContent = 'Reply';
                        const reactionButton = actions.querySelector('[data-reaction-id]');
                        reactionButton.dataset.reactionId = message.id;
                        reactionButton.addEventListener('click', () => postJson(`/messages/reactions/${message.id}/`, { emoji: '❤️' }).then(refreshMessages));
                        if (message.is_mine) {
                            const editButton = document.createElement('button');
                            editButton.type = 'button';
                            editButton.textContent = 'Edit';
                            editButton.addEventListener('click', () => editMessage(message.id, message.body));
                            const deleteButton = document.createElement('button');
                            deleteButton.type = 'button';
                            deleteButton.textContent = 'Delete';
                            deleteButton.addEventListener('click', () => deleteMessage(message.id));
                            actions.append(editButton, deleteButton);
                        }
                        article.appendChild(actions);
                    }

                    if (message.reactions.length) {
                        const reactions = document.createElement('div');
                        reactions.className = 'member-chat-reactions';
                        reactions.textContent = `${message.reactions.length} ❤️`;
                        article.appendChild(reactions);
                    }

                    const time = document.createElement('time');
                    time.textContent = `${message.created_at}${message.is_mine ? ' · Sent' : ''}`;
                    article.appendChild(time);
                    messageList.appendChild(article);
                });
                bindDynamicActions();
            }

            updatePresence(data);
            if (shouldScroll) messageList.scrollTop = messageList.scrollHeight;
        } catch (error) {
            console.debug('Unable to refresh messages.', error);
        }
    };

    const updatePresence = (data) => {
        const typing = document.getElementById('member-chat-typing');
        const presence = document.querySelector('[data-presence]');
        if (typing) typing.hidden = !data.typing;
        if (presence && data.online) presence.textContent = 'Online';

        if (!activeCallId && data.incoming_call && incomingCall) {
            incomingCall.dataset.callId = data.incoming_call.call_id;
            incomingCall.dataset.callType = data.incoming_call.call_type;
            if (incomingName) incomingName.textContent = data.incoming_call.caller_name;
            if (incomingType) incomingType.textContent = data.incoming_call.call_type === 'video' ? 'Incoming video call' : 'Incoming voice call';
            incomingCall.hidden = false;
        } else if (!activeCallId && incomingCall) {
            incomingCall.hidden = true;
        }
    };

    const bindDynamicActions = () => {
        document.querySelectorAll('[data-reply-id]').forEach((button) => {
            if (button.dataset.bound) return;
            button.dataset.bound = '1';
            button.addEventListener('click', () => {
                const replyInput = document.getElementById('chat-reply-to');
                const replyBar = document.getElementById('member-chat-reply-bar');
                const replyText = document.getElementById('member-chat-reply-text');
                if (replyInput) replyInput.value = button.dataset.replyId;
                if (replyText) replyText.textContent = button.dataset.replyBody;
                if (replyBar) replyBar.hidden = false;
                document.getElementById('chat-message')?.focus();
            });
        });
    };

    const editMessage = async (messageId, oldBody) => {
        const body = window.prompt('Edit message', oldBody);
        if (body === null) return;
        await postJson(`/messages/edit/${messageId}/`, { message: body });
        refreshMessages();
    };

    const deleteMessage = async (messageId) => {
        if (!window.confirm('Delete this message?')) return;
        await postJson(`/messages/delete/${messageId}/`);
        refreshMessages();
    };

    const typingUrl = messageList.dataset.updatesUrl?.replace('/updates/', '/typing/');
    const composeTextarea = document.getElementById('chat-message');
    composeTextarea?.addEventListener('input', () => {
        if (!typingUrl) return;
        clearTimeout(typingTimer);
        postJson(typingUrl);
        typingTimer = setTimeout(() => {}, 1000);
    });

    document.getElementById('member-chat-reply-cancel')?.addEventListener('click', () => {
        document.getElementById('chat-reply-to').value = '';
        document.getElementById('member-chat-reply-bar').hidden = true;
    });

    const attachmentButton = document.getElementById('chat-attachment-button');
    const attachmentInput = document.getElementById('chat-attachment-file');
    attachmentButton?.addEventListener('click', () => attachmentInput?.click());
    attachmentInput?.addEventListener('change', () => {
        if (attachmentInput.files.length) attachmentButton.textContent = 'Attached';
    });

    const recordButton = document.getElementById('chat-record-button');
    const voiceFileInput = document.getElementById('chat-voice-file');
    let mediaRecorder = null;
    let voiceChunks = [];

    recordButton?.addEventListener('click', async () => {
        if (mediaRecorder && mediaRecorder.state === 'recording') {
            mediaRecorder.stop();
            return;
        }
        if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) {
            voiceFileInput.hidden = false;
            voiceFileInput.click();
            return;
        }
        try {
            const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
            mediaRecorder = new MediaRecorder(stream);
            voiceChunks = [];
            mediaRecorder.addEventListener('dataavailable', (event) => {
                if (event.data.size) voiceChunks.push(event.data);
            });
            mediaRecorder.addEventListener('stop', () => {
                stream.getTracks().forEach((track) => track.stop());
                const mimeType = mediaRecorder.mimeType || 'audio/webm';
                const extension = mimeType.includes('mp4') ? 'm4a' : 'webm';
                const blob = new Blob(voiceChunks, { type: mimeType });
                const file = new File([blob], `voice-message.${extension}`, { type: mimeType });
                const transfer = new DataTransfer();
                transfer.items.add(file);
                voiceFileInput.files = transfer.files;
                recordButton.textContent = 'Voice ready';
                recordButton.classList.remove('is-recording');
            });
            mediaRecorder.start();
            recordButton.textContent = 'Stop';
            recordButton.classList.add('is-recording');
        } catch (error) {
            console.debug('Microphone unavailable.', error);
            voiceFileInput.hidden = false;
            voiceFileInput.click();
        }
    });

    voiceFileInput?.addEventListener('change', () => {
        if (voiceFileInput.files.length) recordButton.textContent = 'Voice selected';
    });

    const searchInput = document.getElementById('member-chat-search-input');
    const searchResults = document.getElementById('member-chat-search-results');
    let searchTimer = null;
    searchInput?.addEventListener('input', () => {
        clearTimeout(searchTimer);
        searchTimer = setTimeout(async () => {
            const query = searchInput.value.trim();
            if (!query) {
                searchResults.hidden = true;
                searchResults.replaceChildren();
                return;
            }
            const response = await fetch(`/messages/search/?q=${encodeURIComponent(query)}`);
            if (!response.ok) return;
            const data = await response.json();
            searchResults.replaceChildren();
            data.results.forEach((result) => {
                const link = document.createElement('a');
                link.href = `/messages/${result.conversation_user_id}/`;
                link.innerHTML = '<strong></strong><span></span><small></small>';
                link.querySelector('strong').textContent = result.sender_name;
                link.querySelector('span').textContent = result.body;
                link.querySelector('small').textContent = result.created_at;
                searchResults.appendChild(link);
            });
            searchResults.hidden = false;
        }, 220);
    });

    const callOverlay = document.getElementById('member-chat-call-overlay');
    const callStatus = document.getElementById('member-chat-call-status');
    const incomingCall = document.getElementById('member-chat-incoming-call');
    const incomingName = document.getElementById('member-chat-incoming-name');
    const incomingType = document.getElementById('member-chat-incoming-type');
    const localVideo = document.getElementById('member-chat-local-video');
    const remoteVideo = document.getElementById('member-chat-remote-video');
    const remoteAudio = document.getElementById('member-chat-remote-audio');
    const muteButton = document.getElementById('member-chat-mute');
    const cameraButton = document.getElementById('member-chat-camera');
    const hangupButton = document.getElementById('member-chat-hangup');
    const targetMatch = messageList.dataset.updatesUrl?.match(/messages\/(\d+)\/updates/);
    const targetId = targetMatch ? targetMatch[1] : null;

    let activeCallId = null;
    let activeCallType = 'voice';
    let peerConnection = null;
    let localStream = null;
    let signalSince = 0;
    let callPoll = null;

    const closeCall = async (sendEnd = true) => {
        if (sendEnd && activeCallId) {
            await postJson(`/messages/calls/${activeCallId}/end/`);
        }
        if (peerConnection) peerConnection.close();
        if (localStream) localStream.getTracks().forEach((track) => track.stop());
        peerConnection = null;
        localStream = null;
        activeCallId = null;
        signalSince = 0;
        if (callPoll) window.clearInterval(callPoll);
        callPoll = null;
        if (callOverlay) callOverlay.hidden = true;
        if (incomingCall) incomingCall.hidden = true;
        if (localVideo) localVideo.srcObject = null;
        if (remoteVideo) remoteVideo.srcObject = null;
        if (remoteAudio) remoteAudio.srcObject = null;
    };

    const ensurePeerConnection = () => {
        if (peerConnection) return peerConnection;
        peerConnection = new RTCPeerConnection({
            iceServers: [
                { urls: 'stun:stun.l.google.com:19302' },
                { urls: 'stun:stun1.l.google.com:19302' },
            ],
        });
        peerConnection.addEventListener('icecandidate', (event) => {
            if (event.candidate && activeCallId) {
                postJson(`/messages/calls/${activeCallId}/signal/`, {
                    kind: 'ice',
                    payload: JSON.stringify(event.candidate.toJSON()),
                });
            }
        });
        peerConnection.addEventListener('track', (event) => {
            const stream = event.streams[0];
            if (activeCallType === 'video') {
                if (remoteVideo) remoteVideo.srcObject = stream;
            } else if (remoteAudio) {
                remoteAudio.srcObject = stream;
            }
        });
        return peerConnection;
    };

    const getLocalMedia = async (videoEnabled) => {
        if (!navigator.mediaDevices?.getUserMedia) {
            throw new Error('Calls require microphone access and a secure browser connection.');
        }
        localStream = await navigator.mediaDevices.getUserMedia({
            audio: true,
            video: videoEnabled,
        });
        if (localVideo) {
            localVideo.srcObject = videoEnabled ? localStream : null;
            localVideo.hidden = !videoEnabled;
        }
        const pc = ensurePeerConnection();
        localStream.getTracks().forEach((track) => pc.addTrack(track, localStream));
        return localStream;
    };

    const sendSignal = async (kind, payload) => {
        if (!activeCallId) return;
        await postJson(`/messages/calls/${activeCallId}/signal/`, {
            kind,
            payload: JSON.stringify(payload),
        });
    };

    const pollCall = async () => {
        if (!activeCallId) return;
        const statusResponse = await fetch(`/messages/calls/${activeCallId}/status/`);
        if (!statusResponse.ok) return closeCall(false);
        const statusData = await statusResponse.json();
        if (statusData.status === 'ended' || statusData.status === 'declined' || statusData.status === 'missed') {
            if (callStatus) callStatus.textContent = 'Call ended';
            window.setTimeout(() => closeCall(false), 700);
            return;
        }
        if (callStatus) callStatus.textContent = statusData.status === 'active' ? 'Connected' : 'Ringing...';

        const signalsResponse = await fetch(`/messages/calls/${activeCallId}/signals/?since=${signalSince}`);
        if (!signalsResponse.ok) return;
        const signalsData = await signalsResponse.json();
        for (const signal of signalsData.signals) {
            signalSince = Math.max(signalSince, signal.id);
            try {
                if (signal.kind === 'offer') {
                    const pc = ensurePeerConnection();
                    await pc.setRemoteDescription(new RTCSessionDescription(signal.payload));
                    if (!activeCallId) continue;
                    const answer = await pc.createAnswer();
                    await pc.setLocalDescription(answer);
                    await sendSignal('answer', answer);
                } else if (signal.kind === 'answer') {
                    const pc = ensurePeerConnection();
                    await pc.setRemoteDescription(new RTCSessionDescription(signal.payload));
                } else if (signal.kind === 'ice') {
                    const pc = ensurePeerConnection();
                    await pc.addIceCandidate(new RTCIceCandidate(signal.payload));
                } else if (signal.kind === 'mute' || signal.kind === 'camera') {
                    if (signal.kind === 'camera' && remoteVideo) {
                        remoteVideo.style.opacity = signal.payload.enabled ? '1' : '0.25';
                    }
                }
            } catch (error) {
                console.debug('Call signaling update skipped.', error);
            }
        }
    };

    const startCall = async (callType) => {
        if (!targetId) return;
        try {
            const startResponse = await postJson(`/messages/calls/start/${targetId}/`, { call_type: callType });
            if (!startResponse?.call_id) return;
            activeCallId = startResponse.call_id;
            activeCallType = callType;
            if (callOverlay) callOverlay.hidden = false;
            if (callStatus) callStatus.textContent = 'Calling...';
            await getLocalMedia(callType === 'video');

            if (!callPoll) callPoll = window.setInterval(pollCall, 1000);
            pollCall();

            const pc = ensurePeerConnection();
            const offer = await pc.createOffer();
            await pc.setLocalDescription(offer);
            await sendSignal('offer', offer);
        } catch (error) {
            alert(error.message || 'Unable to start this call.');
            closeCall(false);
        }
    };

    const answerCall = async (callId, callType) => {
        try {
            activeCallId = callId;
            activeCallType = callType;
            if (incomingCall) incomingCall.hidden = true;
            if (callOverlay) callOverlay.hidden = false;
            if (callStatus) callStatus.textContent = 'Connecting...';
            await postJson(`/messages/calls/${callId}/answer/`);
            await getLocalMedia(callType === 'video');
            if (!callPoll) callPoll = window.setInterval(pollCall, 1000);
            pollCall();
        } catch (error) {
            alert(error.message || 'Unable to answer this call.');
            closeCall(false);
        }
    };

    document.querySelectorAll('[data-call-type]').forEach((button) => {
        button.addEventListener('click', () => startCall(button.dataset.callType));
    });

    muteButton?.addEventListener('click', () => {
        if (!localStream) return;
        const audioTrack = localStream.getAudioTracks()[0];
        if (!audioTrack) return;
        audioTrack.enabled = !audioTrack.enabled;
        muteButton.classList.toggle('is-active', !audioTrack.enabled);
        sendSignal('mute', { enabled: audioTrack.enabled });
    });

    cameraButton?.addEventListener('click', () => {
        if (!localStream) return;
        const videoTrack = localStream.getVideoTracks()[0];
        if (!videoTrack) return;
        videoTrack.enabled = !videoTrack.enabled;
        cameraButton.classList.toggle('is-active', !videoTrack.enabled);
        if (localVideo) localVideo.style.opacity = videoTrack.enabled ? '1' : '0.25';
        sendSignal('camera', { enabled: videoTrack.enabled });
    });

    hangupButton?.addEventListener('click', () => closeCall(true));

    const incomingAnswer = document.getElementById('member-chat-answer-call');
    const incomingDecline = document.getElementById('member-chat-decline-call');
    incomingAnswer?.addEventListener('click', () => {
        if (!incomingCall?.dataset.callId) return;
        answerCall(incomingCall.dataset.callId, incomingCall.dataset.callType || 'voice');
    });
    incomingDecline?.addEventListener('click', () => {
        if (!incomingCall?.dataset.callId) return;
        postJson(`/messages/calls/${incomingCall.dataset.callId}/end/`).then(() => {
            incomingCall.hidden = true;
        });
    });

    refreshMessages();
    window.setInterval(refreshMessages, 1500);
});
