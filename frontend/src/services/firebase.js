import { initializeApp } from 'firebase/app';
import { getAuth, sendPasswordResetEmail, confirmPasswordReset, verifyPasswordResetCode } from 'firebase/auth';

const firebaseConfig = {
  apiKey: "AIzaSyCDAhvz6rEWCoMbrVQAaprkubYdI_99rjU",
  authDomain: "portoflux-1d3ec.firebaseapp.com",
  projectId: "portoflux-1d3ec",
  storageBucket: "portoflux-1d3ec.firebasestorage.app",
  messagingSenderId: "491342731673",
  appId: "1:491342731673:web:51587a65bd288718a9db08",
  measurementId: "G-PFN7DQSD27"
};

// Initialize Firebase
const app = initializeApp(firebaseConfig);
export const auth = getAuth(app);

// Send password reset email
export const sendPasswordReset = async (email) => {
  try {
    await sendPasswordResetEmail(auth, email, {
      url: `${window.location.origin}/login`, // Redirect after reset
      handleCodeInApp: false,
    });
    return { success: true };
  } catch (error) {
    return { success: false, error: error.message };
  }
};

// Verify reset code from URL
export const verifyResetCode = async (code) => {
  try {
    const email = await verifyPasswordResetCode(auth, code);
    return { success: true, email };
  } catch (error) {
    return { success: false, error: error.message };
  }
};

// Confirm password reset
export const confirmReset = async (code, newPassword) => {
  try {
    await confirmPasswordReset(auth, code, newPassword);
    return { success: true };
  } catch (error) {
    return { success: false, error: error.message };
  }
};

export default app;
