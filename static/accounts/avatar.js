const avatarInput = document.querySelector("[data-avatar-input]");
const avatarPreview = document.querySelector("[data-avatar-preview]");
const savedAvatar = avatarPreview.getAttribute("src");
let avatarURL;
avatarInput.addEventListener("change", () => {
    if (avatarURL) URL.revokeObjectURL(avatarURL);
    const file = avatarInput.files[0];
    avatarURL = file ? URL.createObjectURL(file) : null;
    if (avatarURL || savedAvatar) avatarPreview.src = avatarURL || savedAvatar;
    else avatarPreview.removeAttribute("src");
    avatarPreview.hidden = !(avatarURL || savedAvatar);
});
