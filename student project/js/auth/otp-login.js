/* ====== AUTH JS ====== */

let otpTimerInterval;
let generatedOTP = '';

function sendOTP() {
  const mobile = document.getElementById('mobile-input').value.trim();
  if (!/^\d{10}$/.test(mobile)) {
    showToast('Please enter a valid 10-digit mobile number', 'error');
    return;
  }
  generatedOTP = Math.floor(100000 + Math.random() * 900000).toString();
  console.log('OTP (demo):', generatedOTP); // In real app, send via SMS
  document.getElementById('display-mobile').textContent = '+91 ' + mobile;
  document.getElementById('auth-step-1').classList.remove('active');
  document.getElementById('auth-step-1').classList.add('hidden');
  document.getElementById('auth-step-2').classList.remove('hidden');
  document.getElementById('auth-step-2').classList.add('active');
  startOTPTimer();
  showToast('OTP sent! (Demo OTP: ' + generatedOTP + ')', 'success', 6000);
}

function startOTPTimer() {
  let seconds = 30;
  const countdown = document.getElementById('otp-countdown');
  const timerCount = document.getElementById('timer-count');
  const resendBtn = document.getElementById('resend-btn');
  countdown.classList.remove('hidden');
  resendBtn.classList.add('hidden');
  clearInterval(otpTimerInterval);
  otpTimerInterval = setInterval(() => {
    seconds--;
    timerCount.textContent = seconds + 's';
    if (seconds <= 0) {
      clearInterval(otpTimerInterval);
      countdown.classList.add('hidden');
      resendBtn.classList.remove('hidden');
    }
  }, 1000);
}

function resendOTP() {
  generatedOTP = Math.floor(100000 + Math.random() * 900000).toString();
  console.log('Resent OTP (demo):', generatedOTP);
  startOTPTimer();
  showToast('OTP resent! (Demo OTP: ' + generatedOTP + ')', 'success', 6000);
  ['otp1','otp2','otp3','otp4','otp5','otp6'].forEach(id => {
    document.getElementById(id).value = '';
    document.getElementById(id).classList.remove('filled');
  });
}

function otpNext(input, nextId) {
  input.value = input.value.replace(/\D/g, '');
  if (input.value) {
    input.classList.add('filled');
    if (nextId) document.getElementById(nextId).focus();
  } else {
    input.classList.remove('filled');
  }
}

function verifyOTP() {
  const entered = ['otp1','otp2','otp3','otp4','otp5','otp6']
    .map(id => document.getElementById(id).value).join('');
  if (entered.length < 6) {
    showToast('Please enter the complete 6-digit OTP', 'error'); return;
  }
  if (entered === generatedOTP) {
    clearInterval(otpTimerInterval);
    DB.set('otp_verified', true);
    showToast('OTP verified successfully! 🎉', 'success');
    const profile = DB.get('profile');
    setTimeout(() => {
      if (profile && profile.name) {
        DB.set('logged_in', true);
        showApp();
      } else {
        showScreen('profile-screen');
      }
    }, 800);
  } else {
    showToast('Invalid OTP. Please try again.', 'error');
    ['otp1','otp2','otp3','otp4','otp5','otp6'].forEach(id => {
      const el = document.getElementById(id);
      el.style.borderColor = 'var(--danger)';
      setTimeout(() => el.style.borderColor = '', 1500);
    });
  }
}

function backToMobile() {
  clearInterval(otpTimerInterval);
  document.getElementById('auth-step-2').classList.remove('active');
  document.getElementById('auth-step-2').classList.add('hidden');
  document.getElementById('auth-step-1').classList.remove('hidden');
  document.getElementById('auth-step-1').classList.add('active');
}

// OTP input keyboard handling
document.addEventListener('keydown', e => {
  const otpBoxes = document.querySelectorAll('.otp-box');
  if (!otpBoxes.length) return;
  const focused = document.activeElement;
  if (!focused.classList.contains('otp-box')) return;
  if (e.key === 'Backspace' && !focused.value) {
    const boxes = Array.from(otpBoxes);
    const idx = boxes.indexOf(focused);
    if (idx > 0) boxes[idx - 1].focus();
  }
});
